import { apiClient } from "@/lib/api-client";
import { DURABLE_ACTION_KIND } from "@/types/api/contracts.gen";
import { continueAssistantMessageApiSessionsSessionIdMessagesMessageIdContinuePost } from "@/types/api/sdk.gen";
import type {
  ChatPromptConfig,
  ContinueAssistantMessageRequest,
  ModelCapabilities,
  ProviderRequestPatch,
} from "@/types/api/types.gen";
import type { ChatParams } from "@/types/chat";
import { type MessageId, parseWireModelId, type SessionId, type SessionRevision } from "@/types/semantic-types.gen";
import { createAsyncIterable } from "./chatStream.sse";

type ContinueAssistantMessageResponse = Awaited<
  ReturnType<typeof continueAssistantMessageApiSessionsSessionIdMessagesMessageIdContinuePost>
>;

export interface AssistantContinuationStreamParams {
  sessionId: SessionId;
  sourceMessageId: MessageId;
  sourceParentMessageId: MessageId | null;
  selectedModel: string;
  chatParams: ChatParams;
  capabilities?: ModelCapabilities;
  editedContent?: string | null;
  deleteSourceAfterContinue?: boolean;
  providerRequestPatch?: ProviderRequestPatch | null;
  abortSignal: AbortSignal;
  assistantMessageId: MessageId;
  expectedRevision: SessionRevision;
  chatPromptConfig?: ChatPromptConfig | null;
}

const resolveReadableStream = (response: ContinueAssistantMessageResponse): ReadableStream | null => {
  if (response.data instanceof ReadableStream && !response.data.locked) return response.data;
  const body = response.response?.body;
  if (body && !body.locked) return body;
  try {
    const cloned = response.response?.clone();
    return cloned?.body && !cloned.body.locked ? cloned.body : null;
  } catch (cloneError) {
    console.warn("Failed to clone streaming response:", cloneError);
    return null;
  }
};

const sha256Hex = async (value: string): Promise<string> => {
  const digest = await globalThis.crypto.subtle.digest("SHA-256", new TextEncoder().encode(value));
  return Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, "0")).join("");
};

export const createAssistantContinuationStream = async ({
  sessionId,
  sourceMessageId,
  sourceParentMessageId,
  selectedModel,
  chatParams,
  capabilities,
  editedContent,
  deleteSourceAfterContinue = false,
  providerRequestPatch,
  chatPromptConfig,
  abortSignal,
  assistantMessageId,
  expectedRevision,
}: AssistantContinuationStreamParams) => {
  const cleanedParams = Object.fromEntries(Object.entries(chatParams).filter(([, value]) => value != null));
  const normalizedEditedContent = editedContent ?? null;
  const editedContentDigest = normalizedEditedContent === null ? null : await sha256Hex(normalizedEditedContent);
  const requestBody: ContinueAssistantMessageRequest = {
    target: {
      action_kind: DURABLE_ACTION_KIND.CONTINUE,
      source_assistant_message_id: sourceMessageId,
      parent_message_id: sourceParentMessageId,
      assistant_message_id: assistantMessageId,
      delete_source: deleteSourceAfterContinue,
      edited_content_digest: editedContentDigest,
    },
    assistant_message_id: assistantMessageId,
    expected_revision: expectedRevision,
    edited_content: normalizedEditedContent,
    delete_source_after_continue: deleteSourceAfterContinue,
    model: parseWireModelId(selectedModel),
    params: cleanedParams,
    capabilities,
    chat_prompt_config: chatPromptConfig ?? null,
    provider_request_patch: providerRequestPatch ?? null,
  };

  try {
    const response = await continueAssistantMessageApiSessionsSessionIdMessagesMessageIdContinuePost({
      client: apiClient,
      path: { session_id: sessionId, message_id: sourceMessageId },
      body: requestBody,
      signal: abortSignal,
      parseAs: "stream",
    });
    const stream = resolveReadableStream(response);
    if (!stream) throw new Error("No ReadableStream found in response");
    return createAsyncIterable(stream);
  } catch (error) {
    console.error("API request failed:", error);
    throw error;
  }
};
