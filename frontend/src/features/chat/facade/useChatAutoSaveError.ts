import { useCallback } from "react";

export const useChatAutoSaveError = (
  handleError: (error: unknown, message: string, scope?: string) => unknown,
  translate: (key: string) => string,
) =>
  useCallback(
    (error: unknown) => handleError(error, translate("chat.save.failedRetryable"), "chat-auto-save"),
    [handleError, translate],
  );
