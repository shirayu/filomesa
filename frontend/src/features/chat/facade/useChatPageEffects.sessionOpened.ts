import type { ActivityLogEntry } from "@/features/chat/activityLog/types";
import { buildSessionOpenedEvent } from "@/features/chat/automation/events";
import type { NotifyUserDescriptor } from "@/features/chat/automation/executor.notify";
import { applySessionOpenedAutomation, WorkflowFailError } from "@/features/chat/automation/runtime";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import { workflowFailErrorToOperationError } from "@/features/chat/hooks/useChatStreaming.workflowDebugEntry";
import type { OperationError } from "@/types/errors";
import type { SessionId } from "@/types/semantic-types.gen";
import { type SessionOpenedOpenReason, WORKFLOW_TRIGGER_TYPE } from "@/types/workflow/contracts.gen";
import { buildWorkflowInteractionActivityLogEntry } from "./useChatPageEffects.helpers";

const SESSION_OPENED_TRIGGER = WORKFLOW_TRIGGER_TYPE.CHAT_SESSION_OPENED;

const getEnabledSessionOpenedWorkflowSignature = (workflows: readonly WorkflowDefinition[]): string =>
  workflows
    .filter(
      (workflow) =>
        workflow.enabled && workflow.events.some((e) => e.trigger === SESSION_OPENED_TRIGGER && e.enabled !== false),
    )
    .map((workflow) => workflow.id)
    .sort((a, b) => a.localeCompare(b))
    .join(",");

const getSessionOpenReason = (hasSessionOpened: boolean, sessionId: SessionId | undefined): SessionOpenedOpenReason => {
  if (!hasSessionOpened) {
    return "page_load";
  }
  return sessionId ? "session_switch" : "new_temp_chat";
};

const toWorkflowOperationError = (error: unknown): OperationError => {
  if (error instanceof WorkflowFailError) {
    return workflowFailErrorToOperationError(error);
  }
  return {
    source: "workflow",
    message: error instanceof Error ? error.message : "workflow failed",
    retryable: false,
    cause: error,
  };
};

export interface SessionOpenedRefs {
  hasSessionOpenedRef: React.RefObject<boolean>;
  prevOpenedSessionIdRef: React.RefObject<SessionId | undefined>;
  prevIsTempModeRef: React.RefObject<boolean>;
  prevSessionOpenReasonRef: React.RefObject<SessionOpenedOpenReason | null>;
  enabledSessionOpenedWorkflowSignatureRef: React.RefObject<string>;
  sessionOpenedPendingRef: React.RefObject<boolean>;
  needsRefireRef: React.RefObject<boolean>;
}

interface QueueSessionOpenedAutomationParams extends SessionOpenedRefs {
  sessionId: SessionId | undefined;
  isTempMode: boolean;
  isWorkflowSyncPending: boolean;
  workflows: readonly WorkflowDefinition[];
  applySessionOpenedInteractions: (result: Awaited<ReturnType<typeof applySessionOpenedAutomation>>) => void;
  appendActivityLog: (entry: ActivityLogEntry) => void;
  notifyError: (error: OperationError) => void;
  onNotification: (notification: NotifyUserDescriptor) => void;
  cancelledRef: React.RefObject<boolean>;
}

export const queueSessionOpenedAutomation = ({
  sessionId,
  isTempMode,
  isWorkflowSyncPending,
  workflows,
  applySessionOpenedInteractions,
  appendActivityLog,
  notifyError,
  onNotification,
  cancelledRef,
  hasSessionOpenedRef,
  prevOpenedSessionIdRef,
  prevIsTempModeRef,
  prevSessionOpenReasonRef,
  enabledSessionOpenedWorkflowSignatureRef,
  sessionOpenedPendingRef,
  needsRefireRef,
}: QueueSessionOpenedAutomationParams) => {
  // `session_opened` is intended to fire once per active session.
  // Guard with refs so remounts or effect re-evaluation do not emit duplicate triggers.
  // The only same-session rerun we allow is when the enabled session_opened workflow set changes,
  // which covers async workflow loading and URL-driven enable toggles without rerunning on unrelated state updates.
  // isTempMode change on the same route (e.g. /chat → /chat?temp=true) also triggers a new session_opened
  // because the session context has fundamentally changed without a remount.
  const enabledWorkflowSignature = getEnabledSessionOpenedWorkflowSignature(workflows);
  const shouldRunSessionOpened =
    needsRefireRef.current ||
    !hasSessionOpenedRef.current ||
    prevOpenedSessionIdRef.current !== sessionId ||
    prevIsTempModeRef.current !== isTempMode ||
    enabledSessionOpenedWorkflowSignatureRef.current !== enabledWorkflowSignature;
  if (!shouldRunSessionOpened) {
    return;
  }
  if (isWorkflowSyncPending) {
    return;
  }
  // Consume the refire request now that we are actually about to run.
  needsRefireRef.current = false;

  const isSameSessionRerun =
    hasSessionOpenedRef.current &&
    prevOpenedSessionIdRef.current === sessionId &&
    prevIsTempModeRef.current === isTempMode;
  const openReason = isSameSessionRerun
    ? (prevSessionOpenReasonRef.current ?? getSessionOpenReason(hasSessionOpenedRef.current, sessionId))
    : getSessionOpenReason(hasSessionOpenedRef.current, sessionId);
  hasSessionOpenedRef.current = true;
  prevOpenedSessionIdRef.current = sessionId;
  prevIsTempModeRef.current = isTempMode;
  prevSessionOpenReasonRef.current = openReason;
  enabledSessionOpenedWorkflowSignatureRef.current = enabledWorkflowSignature;

  const event = buildSessionOpenedEvent({
    session_id: sessionId ?? null,
    is_temp_session: isTempMode,
    open_reason: openReason,
  });

  sessionOpenedPendingRef.current = true;
  void applySessionOpenedAutomation({ event, workflows })
    .then((result) => {
      sessionOpenedPendingRef.current = false;
      if (cancelledRef.current) {
        return;
      }
      applySessionOpenedInteractions(result);
      for (const notification of result.notifications) {
        onNotification(notification);
      }
      appendActivityLog(
        buildWorkflowInteractionActivityLogEntry({
          trigger: event.trigger,
          event: event.event,
          selectedWorkflowIds: result.selectedWorkflowIds,
          trace: result.debugTrace,
          interactionStates: result.interactions,
        }),
      );
    })
    .catch((error: unknown) => {
      sessionOpenedPendingRef.current = false;
      if (!cancelledRef.current) {
        notifyError(toWorkflowOperationError(error));
      }
    });
};
