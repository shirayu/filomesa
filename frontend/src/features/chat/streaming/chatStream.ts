import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import {
  selectProviderContextMessages,
  toSessionlessChatCompletionMessage,
} from "@/features/chat/messages/providerRequestMessages";
import { toSaveMessageParts } from "@/features/chat/sessions/savePayload";
import { apiClient } from "@/lib/api-client";
import { DURABLE_ACTION_KIND, type DurableActionKind } from "@/types/api/contracts.gen";
import {
  chatCompletionsApiChatCompletionsPost,
  sendChatMessageApiSessionsSessionIdMessagesPost,
} from "@/types/api/sdk.gen";
import type {
  ChatCompletionRequest,
  ChatPromptConfig,
  ModelCapabilities,
  ProviderRequestOptions,
  SendChatMessageRequest,
} from "@/types/api/types.gen";
import type { ChatParams, Message } from "@/types/chat";
import { type MessageId, parseWireModelId, type SessionId, type SessionRevision } from "@/types/semantic-types.gen";
import { buildDurableActionTarget } from "./chatStream.actionTarget";
import { createAsyncIterable } from "./chatStream.sse";

export type { StreamChunk, StreamingMetadataResponse } from "./chatStream.chunks";
export { processStreamChunk } from "./chatStream.chunks";

export interface ChatStreamParams {
  selectedModel: string;
  chatParams: ChatParams;
  messages: Message[];
  abortSignal: AbortSignal;
  sessionId?: SessionId;
  assistantMessageId?: MessageId;
  expectedRevision?: SessionRevision;
  actionKind?: DurableActionKind;
  actionSourceMessageId?: MessageId | null;
  capabilities?: ModelCapabilities;
  providerRequestOptions?: ProviderRequestOptions | null;
  chatPromptConfig?: ChatPromptConfig | null;
}

type ChatCompletionResponse = Awaited<ReturnType<typeof chatCompletionsApiChatCompletionsPost>>;
type SendChatMessageResponse = Awaited<ReturnType<typeof sendChatMessageApiSessionsSessionIdMessagesPost>>;

const resolveReadableStream = (response: ChatCompletionResponse | SendChatMessageResponse): ReadableStream | null => {
  const fromData = response.data;
  if (fromData instanceof ReadableStream && !fromData.locked) {
    return fromData;
  }

  const rawResponse = response.response;
  if (!rawResponse) {
    return null;
  }

  if (rawResponse.body && !rawResponse.body.locked) {
    return rawResponse.body;
  }

  try {
    const cloned = rawResponse.clone();
    if (cloned.body && !cloned.body.locked) {
      return cloned.body;
    }
  } catch (cloneError) {
    console.warn("Failed to clone streaming response:", cloneError);
  }

  return null;
};

const resolveStreamIterable = async (response: ChatCompletionResponse | SendChatMessageResponse) => {
  const stream = resolveReadableStream(response);
  if (stream) {
    return createAsyncIterable(stream);
  }
  throw new Error("No ReadableStream found in response");
};

export { createAssistantContinuationStream } from "./chatStream.continuation";

export const createChatStream = async ({
  selectedModel,
  chatParams,
  messages,
  abortSignal,
  sessionId,
  assistantMessageId,
  expectedRevision,
  actionKind,
  actionSourceMessageId,
  capabilities,
  providerRequestOptions,
  chatPromptConfig,
}: ChatStreamParams) => {
  // Remove null and undefined values from chatParams to avoid validation errors
  const cleanedParams = Object.fromEntries(
    Object.entries(chatParams).filter(([, value]) => value !== null && value !== undefined),
  );

  if (sessionId) {
    return createPersistedChatStream({
      selectedModel,
      cleanedParams,
      messages,
      abortSignal,
      sessionId,
      assistantMessageId,
      expectedRevision,
      actionKind,
      actionSourceMessageId,
      capabilities,
      providerRequestOptions,
      chatPromptConfig,
    });
  }

  const requestBody: ChatCompletionRequest = {
    model: parseWireModelId(selectedModel),
    messages: selectProviderContextMessages(messages).map(toSessionlessChatCompletionMessage),
    stream: true,
    ...cleanedParams,
    ...(providerRequestOptions ? { provider_request_options: providerRequestOptions } : {}),
  };

  try {
    const response = await chatCompletionsApiChatCompletionsPost({
      client: apiClient,
      body: requestBody,
      signal: abortSignal,
      parseAs: "stream",
    });

    return resolveStreamIterable(response);
  } catch (error) {
    console.error("API request failed:", error);
    throw error;
  }
};

const createPersistedChatStream = async ({
  selectedModel,
  cleanedParams,
  messages,
  abortSignal,
  sessionId,
  assistantMessageId,
  expectedRevision,
  actionKind,
  actionSourceMessageId,
  capabilities,
  providerRequestOptions,
  chatPromptConfig,
}: {
  selectedModel: string;
  cleanedParams: Record<string, unknown>;
  messages: Message[];
  abortSignal: AbortSignal;
  sessionId: SessionId;
  assistantMessageId?: MessageId;
  expectedRevision?: SessionRevision;
  actionKind?: DurableActionKind;
  actionSourceMessageId?: MessageId | null;
  capabilities?: ModelCapabilities;
  providerRequestOptions?: ProviderRequestOptions | null;
  chatPromptConfig?: ChatPromptConfig | null;
}) => {
  const lastMessage = messages[messages.length - 1];
  if (!lastMessage) {
    throw new Error("No messages to send");
  }
  if (!assistantMessageId) {
    throw new Error("No assistant message ID for persisted stream");
  }
  if (expectedRevision === undefined) {
    throw new Error("No expected revision for persisted stream");
  }

  const durableActionKind = actionKind ?? DURABLE_ACTION_KIND.SEND;
  const requestBody: SendChatMessageRequest = {
    action_kind: durableActionKind,
    target: buildDurableActionTarget(durableActionKind, lastMessage, assistantMessageId, actionSourceMessageId),
    assistant_message_id: assistantMessageId,
    expected_revision: expectedRevision,
    message: {
      id: lastMessage.id,
      role: lastMessage.role,
      parts: lastMessage.parts
        ? toSaveMessageParts(lastMessage.parts)
        : [{ type: "text" as const, text: extractDisplayText(lastMessage) }],
      parent_chat_message_id: lastMessage.parent_chat_message_id,
      continuation_source_message_id: lastMessage.continuation_source_message_id,
      edited_source_message_id: lastMessage.edited_source_message_id,
    },
    model: parseWireModelId(selectedModel),
    params: cleanedParams,
    capabilities,
    provider_request_options: providerRequestOptions ?? null,
    chat_prompt_config: chatPromptConfig ?? null,
  };

  try {
    const response = await sendChatMessageApiSessionsSessionIdMessagesPost({
      client: apiClient,
      path: { session_id: sessionId },
      body: requestBody,
      signal: abortSignal,
      parseAs: "stream",
    });

    return resolveStreamIterable(response);
  } catch (error) {
    console.error("API request failed:", error);
    throw error;
  }
};
