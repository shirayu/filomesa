import { useEffect } from "react";
import type { ActivityLogEntry } from "@/features/chat/activityLog/types";
import type { OperationError } from "@/types/errors";
import { buildErrorActivityLogEntry } from "./useChatPageEffects.helpers";

interface UseErrorLoggingEffectParams {
  error: OperationError | null;
  notifyError: (error: OperationError) => void;
  appendActivityLog: (entry: ActivityLogEntry) => void;
  loggedErrorRef: React.RefObject<OperationError | null>;
}

export const useErrorLoggingEffect = ({
  error,
  notifyError,
  appendActivityLog,
  loggedErrorRef,
}: UseErrorLoggingEffectParams) => {
  useEffect(() => {
    if (error && error !== loggedErrorRef.current) {
      loggedErrorRef.current = error;
      notifyError(error);
      if (error.source !== "workflow") {
        appendActivityLog(buildErrorActivityLogEntry(error));
      }
    }
  }, [error, notifyError, appendActivityLog, loggedErrorRef]);
};
