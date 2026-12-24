import type { RequestMessagesMode, RequestMessagesMutationStartIndex } from "@/features/chat/automation/runtime";
import { registerSessionRevisionRecovery } from "@/features/chat/sessions/chatSaveCoordinator";
import * as chatStream from "@/features/chat/streaming/chatStream";
import { DURABLE_ACTION_KIND, type DurableActionKind, PROVIDER_REQUEST_PATCH_MODE } from "@/types/api/contracts.gen";
import type { ChatPromptConfig, ProviderRequestOptions, ProviderRequestPatch } from "@/types/api/types.gen";
import type { ChatParams, Message } from "@/types/chat";
import type { MessageId, SessionRevision } from "@/types/semantic-types.gen";
import type { StreamFinishedStatus } from "@/types/workflow/contracts.gen";
import { BEFORE_STREAM_START_REQUEST_SOURCE_KIND } from "@/types/workflow/contracts.gen";
import { selectProviderContextMessages, toProviderRequestPatchMessage } from "../messages/providerRequestMessages";
import type { StreamingCallbacks, StreamOptions } from "./useChatStreaming";

/**
 * Continuation provider patch carries only the workflow's text-like delta, never the
 * full effective history: backend-held attachments for `unchanged` context messages
 * must not be re-serialized through the patch's text/text_attachment/reasoning-only contract.
 */
const createContinuationProviderPatch = (
  effectiveChatParams: ChatParams,
  providerRequestOptions: ProviderRequestOptions | null,
  requestMessagesMode: RequestMessagesMode,
  requestMessagesMutationStartIndex: RequestMessagesMutationStartIndex,
  automationRequestMessagesDelta: Message[],
): ProviderRequestPatch => {
  if (requestMessagesMode === "unchanged" && requestMessagesMutationStartIndex !== null) {
    throw new Error("Unchanged automation request messages must not have a mutation boundary");
  }
  if (requestMessagesMode !== "unchanged" && requestMessagesMutationStartIndex === null) {
    throw new Error(`Automation request-message ${requestMessagesMode} mutation must have a boundary`);
  }
  if (requestMessagesMode !== "unchanged" && automationRequestMessagesDelta.length === 0) {
    throw new Error(`Automation request-message ${requestMessagesMode} mutation must include messages`);
  }
  return {
    params: effectiveChatParams,
    provider_request_options: providerRequestOptions,
    ...(requestMessagesMode === "unchanged"
      ? {}
      : {
          request_messages:
            selectProviderContextMessages(automationRequestMessagesDelta).map(toProviderRequestPatchMessage),
          request_messages_mode:
            requestMessagesMode === "replace"
              ? PROVIDER_REQUEST_PATCH_MODE.REPLACE
              : PROVIDER_REQUEST_PATCH_MODE.APPEND,
        }),
  };
};

const durableActionKindByRequestSource = (source: StreamOptions["requestSource"]): DurableActionKind => {
  switch (source.kind) {
    case BEFORE_STREAM_START_REQUEST_SOURCE_KIND.CHAT_INPUT:
      return DURABLE_ACTION_KIND.SEND;
    case BEFORE_STREAM_START_REQUEST_SOURCE_KIND.MESSAGE_EDIT:
      return DURABLE_ACTION_KIND.EDIT_SUBMIT;
    case BEFORE_STREAM_START_REQUEST_SOURCE_KIND.MESSAGE_RESEND:
      return DURABLE_ACTION_KIND.RESEND;
    case BEFORE_STREAM_START_REQUEST_SOURCE_KIND.ASSISTANT_REGENERATE:
      return DURABLE_ACTION_KIND.REGENERATE;
    case BEFORE_STREAM_START_REQUEST_SOURCE_KIND.ASSISTANT_CONTINUE:
      return DURABLE_ACTION_KIND.CONTINUE;
    default:
      throw new Error(`Unsupported durable action request source: ${source.kind}`);
  }
};

export const createStreamForExpectedRevision = async (input: {
  options: StreamOptions;
  selectedModel: string;
  effectiveChatParams: ChatParams;
  effectiveChatPromptConfig: ChatPromptConfig | null;
  providerRequestOptions?: ProviderRequestOptions | null;
  effectiveRequestMessages: Message[];
  requestMessagesMode: RequestMessagesMode;
  requestMessagesMutationStartIndex: RequestMessagesMutationStartIndex;
  automationRequestMessagesDelta: Message[];
  assistantMessageId: MessageId;
  continuationSourceMessageId?: MessageId | null;
  abortSignal: AbortSignal;
  expectedRevision?: SessionRevision;
}) => {
  if (input.requestMessagesMode === "unchanged" && input.requestMessagesMutationStartIndex !== null) {
    throw new Error("Unchanged automation request messages must not have a mutation boundary");
  }
  if (input.requestMessagesMode !== "unchanged" && input.requestMessagesMutationStartIndex === null) {
    throw new Error(`Automation request-message ${input.requestMessagesMode} mutation must have a boundary`);
  }
  if (input.requestMessagesMode !== "unchanged" && input.automationRequestMessagesDelta.length === 0) {
    throw new Error(`Automation request-message ${input.requestMessagesMode} mutation must include messages`);
  }
  const sessionId = input.options.sessionId;
  if (!sessionId) {
    return chatStream.createChatStream({
      selectedModel: input.selectedModel,
      chatParams: input.effectiveChatParams,
      messages: input.effectiveRequestMessages,
      abortSignal: input.abortSignal,
      assistantMessageId: input.assistantMessageId,
      capabilities: input.options.modelCapabilities,
      providerRequestOptions: input.providerRequestOptions ?? null,
      chatPromptConfig: input.effectiveChatPromptConfig,
    });
  }

  if (input.expectedRevision === undefined) {
    throw new Error("Expected revision is required for persisted stream");
  }

  if (input.continuationSourceMessageId) {
    const sourceMessage = input.options.requestMessages.find(
      (message) => message.id === input.continuationSourceMessageId,
    );
    return chatStream.createAssistantContinuationStream({
      abortSignal: input.abortSignal,
      assistantMessageId: input.assistantMessageId,
      chatParams: input.effectiveChatParams,
      deleteSourceAfterContinue: input.options.deleteSourceAfterContinue,
      editedContent: input.options.continuationEditedContent,
      expectedRevision: input.expectedRevision,
      providerRequestPatch: createContinuationProviderPatch(
        input.effectiveChatParams,
        input.providerRequestOptions ?? null,
        input.requestMessagesMode,
        input.requestMessagesMutationStartIndex,
        input.automationRequestMessagesDelta,
      ),
      chatPromptConfig: input.effectiveChatPromptConfig,
      selectedModel: input.selectedModel,
      sessionId,
      sourceMessageId: input.continuationSourceMessageId,
      sourceParentMessageId: sourceMessage?.parent_chat_message_id ?? null,
      capabilities: input.options.modelCapabilities,
    });
  }

  // Persisted non-continuation only carries a single typed message (the latest
  // one) to the backend; there is no provider-only request-message patch channel
  // for it. A workflow append/replace mutation here cannot be honored silently,
  // so fail closed instead of sending an un-mutated or partially-mutated request.
  if (input.requestMessagesMode !== "unchanged") {
    throw new Error(
      `Automation request-message mutation (${input.requestMessagesMode}) is not supported for persisted non-continuation sends`,
    );
  }

  return chatStream.createChatStream({
    selectedModel: input.selectedModel,
    chatParams: input.effectiveChatParams,
    messages: [input.options.requestBuilder.latestMessage],
    abortSignal: input.abortSignal,
    sessionId,
    assistantMessageId: input.assistantMessageId,
    expectedRevision: input.expectedRevision,
    actionKind: durableActionKindByRequestSource(input.options.requestSource),
    actionSourceMessageId: input.options.requestSource.messageId,
    capabilities: input.options.modelCapabilities,
    providerRequestOptions: input.providerRequestOptions ?? null,
    chatPromptConfig: input.effectiveChatPromptConfig,
  });
};

export const recoverAbortedSessionRevision = async (input: {
  options: StreamOptions;
  callbacks: StreamingCallbacks;
  streamStatus: StreamFinishedStatus;
  partialContent: string;
  partialReasoning: string;
}): Promise<void> => {
  const sessionId = input.options.sessionId;
  if (
    !sessionId ||
    input.streamStatus !== "aborted" ||
    input.options.abortPolicy === "discard-partial" ||
    (input.partialContent.length === 0 && input.partialReasoning.length === 0) ||
    !input.callbacks.recoverSessionRevision
  ) {
    return;
  }

  const recoverSessionRevision = input.callbacks.recoverSessionRevision;
  await registerSessionRevisionRecovery(sessionId, () => recoverSessionRevision(sessionId));
};

export const recoverAbortedSessionRevisionForFinalState = async (input: {
  options: StreamOptions;
  callbacks: StreamingCallbacks;
  streamStatus: StreamFinishedStatus;
  partialContent: string;
  partialReasoning: string;
}): Promise<void> => {
  try {
    await recoverAbortedSessionRevision(input);
  } catch (recoveryError) {
    console.error("Failed to recover aborted chat session revision:", recoveryError);
  }
};

export const recoverAbortedSessionRevisionValue = async (input: {
  options: StreamOptions;
  callbacks: StreamingCallbacks;
  streamStatus: StreamFinishedStatus;
  partialContent: string;
  partialReasoning: string;
}): Promise<SessionRevision | null | undefined | false> => {
  const sessionId = input.options.sessionId;
  if (
    !sessionId ||
    input.streamStatus !== "aborted" ||
    input.options.abortPolicy === "discard-partial" ||
    (input.partialContent.length === 0 && input.partialReasoning.length === 0) ||
    !input.callbacks.recoverSessionRevision
  ) {
    return false;
  }

  return input.callbacks.recoverSessionRevision(sessionId);
};
