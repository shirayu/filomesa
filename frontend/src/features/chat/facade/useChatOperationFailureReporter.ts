import { useCallback } from "react";
import { useTranslation } from "react-i18next";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import { CHAT_ERROR_CODE } from "@/types/api/contracts.gen";
import type { OperationError, OperationErrorCode } from "@/types/errors";

type Translate = (key: string) => string;
type OperationMessageResolver = (t: Translate) => string;

/**
 * Closed map from backend error code to a fixed, localized operation message.
 * Messages never interpolate upstream detail or context. Add a code here to
 * give it a dedicated toast; unlisted codes keep the generic send failure.
 */
const OPERATION_MESSAGE_BY_ERROR_CODE: Partial<Record<OperationErrorCode, OperationMessageResolver>> = {
  [CHAT_ERROR_CODE.CONTEXT_SIZE_EXCEEDED]: (t) => t("chat.failure.contextSizeExceeded"),
};

export const resolveChatOperationMessage = (error: OperationError, t: Translate): string => {
  if (error.source === "workflow") return t("chat.failure.workflowFailed");
  const resolver = error.code === undefined ? undefined : OPERATION_MESSAGE_BY_ERROR_CODE[error.code];
  return resolver ? resolver(t) : t("chat.failure.sendFailed");
};

export const useChatOperationFailureReporter = () => {
  const { t } = useTranslation();
  const { notifyError } = useApiErrorHandler("chat");

  return useCallback(
    (error: OperationError) => {
      notifyError(error, {
        source: error.source === "workflow" ? "workflow" : "chat",
        operationMessage: resolveChatOperationMessage(error, t),
      });
    },
    [notifyError, t],
  );
};
