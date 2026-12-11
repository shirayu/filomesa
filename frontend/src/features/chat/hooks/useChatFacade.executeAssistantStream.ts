import { useCallback } from "react";
import { useTranslation } from "react-i18next";
import type { WorkflowActivityLogEntry } from "@/features/chat/activityLog/types";
import type { BeforeStreamStartRequestSource } from "@/features/chat/automation/events";
import type { NotifyUserDescriptor } from "@/features/chat/automation/executor.notify";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import type { ModelControlContextValue } from "@/hooks/resources/modelControlContext";
import { ModelLeaseUnavailableError } from "@/hooks/resources/useModelOperationLease";
import type { ChatPromptConfig, ModelCapabilities } from "@/types/api/types.gen";
import type { ChatParams, Message } from "@/types/chat";
import type { MessageId, SessionId, WireModelId } from "@/types/semantic-types.gen";
import { BEFORE_STREAM_START_REQUEST_SOURCE_KIND } from "@/types/workflow/contracts.gen";
import type { useChatStreaming } from "./useChatStreaming";

export interface UseExecuteAssistantStreamOptions {
  streaming: ReturnType<typeof useChatStreaming>;
  setError: (error: null) => void;
  currentSessionId: SessionId | undefined;
  selectedModel: WireModelId | null;
  chatParams: ChatParams;
  modelCapabilities?: ModelCapabilities;
  chatPromptConfig?: ChatPromptConfig | null;
  automationWorkflows?: readonly WorkflowDefinition[];
  onWorkflowDebug?: (entry: WorkflowActivityLogEntry) => void;
  onNotification?: (notification: NotifyUserDescriptor) => void;
  runWithModelLease?: ModelControlContextValue["runWithModelLease"];
}

/**
 * Builds the executeAssistantStream callback shared by send/regenerate/resend/continue,
 * wiring session/model/params context and signal-gated workflow callbacks into
 * useChatStreaming's executeStream.
 */
export const useExecuteAssistantStream = ({
  streaming,
  setError,
  currentSessionId,
  selectedModel,
  chatParams,
  modelCapabilities,
  chatPromptConfig,
  automationWorkflows,
  onWorkflowDebug,
  onNotification,
  runWithModelLease,
}: UseExecuteAssistantStreamOptions) => {
  const { handleError } = useApiErrorHandler("chat");
  const { t } = useTranslation();

  return useCallback(
    async (
      requestMessages: Message[],
      assistantMessageId: MessageId,
      regeneratingSourceMessageId: MessageId | null | undefined,
      initialContent: string | undefined,
      continuationSourceMessageId: MessageId | null | undefined,
      requestSource: BeforeStreamStartRequestSource,
      requestBuilder: {
        historyMessages: Message[];
        latestMessage: Message;
        providerOnlyTrailingMessages?: Message[];
      },
      signal?: AbortSignal,
      continuationOptions?: { editedContent?: string | null; deleteSourceAfterContinue?: boolean },
      abortPolicy?: "commit-partial" | "discard-partial",
    ) => {
      setError(null);
      const execute = () =>
        streaming.executeStream({
          sessionId: currentSessionId,
          selectedModel,
          chatParams,
          modelCapabilities,
          chatPromptConfig,
          automationWorkflows,
          requestMessages,
          assistantMessageId,
          regeneratingSourceMessageId,
          initialContent,
          continuationSourceMessageId,
          continuationEditedContent: continuationOptions?.editedContent,
          deleteSourceAfterContinue: continuationOptions?.deleteSourceAfterContinue,
          requestSource: requestSource ?? {
            kind: BEFORE_STREAM_START_REQUEST_SOURCE_KIND.CHAT_INPUT,
            messageId: null,
            mode: null,
          },
          requestBuilder,
          onWorkflowDebug: signal
            ? (entry) => {
                if (!signal.aborted) onWorkflowDebug?.(entry);
              }
            : onWorkflowDebug,
          onNotification: signal
            ? (notification) => {
                if (!signal.aborted) onNotification?.(notification);
              }
            : onNotification,
          signal,
          abortPolicy,
        });
      if (!selectedModel || !runWithModelLease) return execute();
      try {
        return await runWithModelLease(selectedModel, execute, { startIfStopped: false });
      } catch (error) {
        if (!(error instanceof ModelLeaseUnavailableError)) throw error;
        handleError(error, t("chat.models.operationLeaseFailed", { model: selectedModel }));
        return execute();
      }
    },
    [
      automationWorkflows,
      chatParams,
      modelCapabilities,
      chatPromptConfig,
      currentSessionId,
      onNotification,
      onWorkflowDebug,
      handleError,
      runWithModelLease,
      selectedModel,
      setError,
      streaming,
      t,
    ],
  );
};
