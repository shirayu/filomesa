import { useCallback, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import type { ActivityLogEntry } from "@/features/chat/activityLog/types";
import type { NotifyUserDescriptor } from "@/features/chat/automation/executor.notify";
import { parseWorkflowNotificationLevel } from "@/features/chat/automation/notifyLevels";
import type { SessionOpenedAutomationResult, WorkflowInteractionState } from "@/features/chat/automation/runtime";
import type { InteractionDefinition } from "@/features/chat/automation/types";
import { useChatNotificationScope, useNotificationActions } from "@/hooks/useNotifications";
import type { WorkflowId } from "@/types/semantic-types.gen";

export interface ChatWorkflowState {
  activityLogs: ActivityLogEntry[];
  appendActivityLog: (entry: ActivityLogEntry) => void;
  clearActivityLogs: () => void;
  workflowInteractions: WorkflowInteractionState[];
  clearWorkflowInteractions: () => void;
  applySessionOpenedInteractions: (result: SessionOpenedAutomationResult) => void;
  applyStreamFinishedInteractions: (interactionStates: WorkflowInteractionState[]) => void;
  applyUiActionInteractions: (
    targetWorkflowId: WorkflowId,
    nextInteractions: InteractionDefinition[],
    clearOnAction?: boolean,
  ) => void;
  showWorkflowNotification: (notification: NotifyUserDescriptor) => void;
}

export const useChatWorkflowState = (): ChatWorkflowState => {
  const { t } = useTranslation();
  const { notify } = useNotificationActions();
  const notificationScope = useChatNotificationScope();
  const [activityLogs, setActivityLogs] = useState<ActivityLogEntry[]>([]);
  const [workflowInteractions, setWorkflowInteractions] = useState<WorkflowInteractionState[]>([]);
  const streamWorkflowIdsRef = useRef<Set<WorkflowId>>(new Set());
  const sessionOpenedWorkflowIdsRef = useRef<Set<WorkflowId>>(new Set());

  const appendActivityLog = useCallback((entry: ActivityLogEntry) => {
    setActivityLogs((current) => [...current, entry].slice(-20));
  }, []);

  const clearActivityLogs = useCallback(() => {
    setActivityLogs([]);
  }, []);

  const showWorkflowNotification = useCallback(
    (notification: NotifyUserDescriptor) => {
      const message = notification.message ?? (notification.messageKey ? t(notification.messageKey) : "");
      if (!message) return;
      const level = parseWorkflowNotificationLevel(notification.level);
      if (level === null) return;
      notify({
        kind: "user-message",
        level,
        source: "workflow",
        message,
        ...(notificationScope ? { scope: notificationScope } : {}),
      });
    },
    [notificationScope, t, notify],
  );

  const clearWorkflowInteractions = useCallback(() => {
    streamWorkflowIdsRef.current = new Set();
    sessionOpenedWorkflowIdsRef.current = new Set();
    setWorkflowInteractions([]);
  }, []);

  const applySessionOpenedInteractions = useCallback((result: SessionOpenedAutomationResult) => {
    const prevSessionOpenedIds = sessionOpenedWorkflowIdsRef.current;
    sessionOpenedWorkflowIdsRef.current = new Set(result.interactions.map((e) => e.workflow_id));

    setWorkflowInteractions((prev) => {
      // Preserve stream_finished interactions across session_opened re-runs (e.g. navigation
      // after first auto-save), but not for workflows that session_opened previously produced
      // and no longer does — those interactions must be cleared.
      const streamIds = streamWorkflowIdsRef.current;
      const preserved = prev.filter((e) => streamIds.has(e.workflow_id) && !prevSessionOpenedIds.has(e.workflow_id));
      return [...result.interactions, ...preserved];
    });
  }, []);

  const applyStreamFinishedInteractions = useCallback((interactionStates: WorkflowInteractionState[]) => {
    setWorkflowInteractions((prev) => {
      const previousStreamWorkflowIds = streamWorkflowIdsRef.current;
      const nextStreamWorkflowIds = new Set(interactionStates.map((state) => state.workflow_id));
      streamWorkflowIdsRef.current = nextStreamWorkflowIds;
      const filtered = prev.filter(
        (entry) => !previousStreamWorkflowIds.has(entry.workflow_id) && !nextStreamWorkflowIds.has(entry.workflow_id),
      );
      return [...filtered, ...interactionStates.filter((state) => state.interactions.length > 0)];
    });
  }, []);

  const applyUiActionInteractions = useCallback(
    (targetWorkflowId: WorkflowId, nextInteractions: InteractionDefinition[], clearOnAction = true) => {
      setWorkflowInteractions((prev) => {
        if (!clearOnAction && nextInteractions.length === 0) {
          return prev;
        }
        const nextState: WorkflowInteractionState = {
          workflow_id: targetWorkflowId,
          interactions: nextInteractions,
        };
        const index = prev.findIndex((entry) => entry.workflow_id === targetWorkflowId);
        if (index >= 0) {
          const updated = [...prev];
          updated[index] = nextState;
          return updated;
        }
        return [...prev, nextState];
      });
    },
    [],
  );

  return {
    activityLogs,
    appendActivityLog,
    clearActivityLogs,
    workflowInteractions,
    clearWorkflowInteractions,
    applySessionOpenedInteractions,
    applyStreamFinishedInteractions,
    applyUiActionInteractions,
    showWorkflowNotification,
  };
};
