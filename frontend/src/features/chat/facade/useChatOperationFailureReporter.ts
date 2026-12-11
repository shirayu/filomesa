import { useCallback } from "react";
import { useTranslation } from "react-i18next";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import type { OperationError } from "@/types/errors";

export const useChatOperationFailureReporter = () => {
  const { t } = useTranslation();
  const { notifyError } = useApiErrorHandler("chat");

  return useCallback(
    (error: OperationError) => {
      const workflowFailure = error.source === "workflow";
      notifyError(error, {
        source: workflowFailure ? "workflow" : "chat",
        operationMessage: workflowFailure ? t("chat.failure.workflowFailed") : t("chat.failure.sendFailed"),
      });
    },
    [notifyError, t],
  );
};
