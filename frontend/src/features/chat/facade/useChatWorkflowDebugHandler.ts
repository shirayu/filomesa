import { useCallback } from "react";
import type { ActivityLogEntry } from "@/features/chat/activityLog/types";
import { saveWorkflowExecutionHistoryEntry } from "@/features/chat/execution-history/useWorkflowExecutionHistory.persistence";
import type { SessionId } from "@/types/semantic-types.gen";
import { autoSaveWorkflowExecutionTarget } from "./useChatPageState.autoSaveWorkflowExecution";

/**
 * Wraps appendActivityLog so a workflow-completion entry is also auto-saved
 * server-side when the user enabled auto-save, without adding a network call
 * to the automation runtime itself.
 */
export const useChatWorkflowDebugHandler = ({
  appendActivityLog,
  isTempMode,
  currentSessionId,
  autoSaveEnabled,
  onAutoSaveError,
}: {
  appendActivityLog: (entry: ActivityLogEntry) => void;
  isTempMode: boolean;
  currentSessionId: SessionId | undefined;
  autoSaveEnabled: boolean;
  onAutoSaveError: (error: unknown, message: string) => void;
}) =>
  useCallback(
    (entry: ActivityLogEntry) => {
      appendActivityLog(entry);
      const target = autoSaveWorkflowExecutionTarget({
        entry,
        isTempMode,
        sessionId: currentSessionId,
        autoSaveEnabled,
      });
      if (target) {
        void saveWorkflowExecutionHistoryEntry({
          sessionId: target.sessionId,
          timestamp: target.entry.timestamp,
          trace: target.entry.trace,
        }).catch((error: unknown) => {
          onAutoSaveError(error, "Failed to auto-save workflow execution history");
        });
      }
    },
    [appendActivityLog, isTempMode, currentSessionId, autoSaveEnabled, onAutoSaveError],
  );
