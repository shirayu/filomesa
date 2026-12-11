import type { ActivityLogEntry, WorkflowActivityLogEntry } from "@/features/chat/activityLog/types";
import type { SessionId } from "@/types/semantic-types.gen";

/**
 * Auto-save only applies to workflow entries with a persisted session: temp chats
 * have no session_id to attach server-side history to, and non-workflow entries
 * (errors, interaction-only logs) carry no execution trace to save.
 */
export const autoSaveWorkflowExecutionTarget = ({
  entry,
  isTempMode,
  sessionId,
  autoSaveEnabled,
}: {
  entry: ActivityLogEntry;
  isTempMode: boolean;
  sessionId: SessionId | null | undefined;
  autoSaveEnabled: boolean;
}): { entry: WorkflowActivityLogEntry; sessionId: SessionId } | null => {
  if (!autoSaveEnabled || isTempMode || !sessionId || entry.kind !== "workflow" || entry.trace.length === 0) {
    return null;
  }
  return { entry, sessionId };
};
