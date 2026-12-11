import type { AutomationGuardStore } from "@/features/chat/automation/guards";
import type { MessageOrderedAttachmentParts } from "@/features/chat/messages/components/MessageAttachmentSections";
import type { TempChatSaveResult } from "@/hooks/useTempChatSaveAction";
import type { WorkflowId, WorkflowRunId } from "@/types/semantic-types.gen";

export const assertSemanticTypeBoundaries = (
  guardStore: AutomationGuardStore,
  workflowId: WorkflowId,
  runId: WorkflowRunId,
): void => {
  // @ts-expect-error Raw strings must not cross the workflow cleanup boundary.
  guardStore.clear("raw-workflow-id", runId);

  // @ts-expect-error Saved session results must retain the SessionId brand.
  const rawSaveResult: TempChatSaveResult = { status: "saved", sessionId: "raw-session-id" };
  // @ts-expect-error Attachment props must retain the MessageId brand.
  const rawMessageId: Parameters<typeof MessageOrderedAttachmentParts>[0]["messageId"] = "raw-message-id";
  void [workflowId, rawSaveResult, rawMessageId];
};
