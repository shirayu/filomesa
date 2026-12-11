import { v7 as uuidv7 } from "uuid";
import { MESSAGE_ROLE, type MessageRole } from "@/types/api/contracts.gen";
import type {
  ChatParams as ApiChatParams,
  ChatMessageResponse,
  DecisionInputPart,
  DecisionOutputPart,
  DocumentPart,
  ImagePart,
  ImagePartResponse,
  InputAudioPart,
  InputAudioPartResponse,
  OutputAudioPart,
  ReasoningPart,
  TextAttachmentPart,
  TextPart,
  UnknownPart,
} from "@/types/api/types.gen";
import type { ActionId, MessageId, SessionId } from "@/types/semantic-types.gen";
import { parseMessageId } from "@/types/semantic-types.gen";

// Domain image/audio parts are asset references only. The asset-owned filename and original size come from
// the response (or from the local attachment before it is saved) and are never sent back in save requests.
export type PersistableAttachmentPart = ImagePart | InputAudioPart | TextAttachmentPart;
export type LocalImagePartWithRepresentations = ImagePart &
  Pick<ImagePartResponse, "filename" | "original_size_bytes" | "display_url" | "full_url" | "download_url">;
export type RenderableImagePart = ImagePart &
  Partial<Pick<ImagePartResponse, "filename" | "original_size_bytes" | "display_url" | "full_url" | "download_url">>;
export type LocalInputAudioPartWithRepresentations = InputAudioPart &
  Pick<InputAudioPartResponse, "filename" | "original_size_bytes" | "display_url" | "full_url" | "download_url">;
export type RenderableInputAudioPart = InputAudioPart &
  Partial<
    Pick<InputAudioPartResponse, "filename" | "original_size_bytes" | "display_url" | "full_url" | "download_url">
  >;
export type RenderableAttachmentPart = RenderableImagePart | RenderableInputAudioPart | TextAttachmentPart;
export type MessagePart =
  | TextPart
  | TextAttachmentPart
  | RenderableImagePart
  | RenderableInputAudioPart
  | OutputAudioPart
  | DocumentPart
  | ReasoningPart
  | DecisionInputPart
  | DecisionOutputPart
  | UnknownPart;

export type ChatParams = ApiChatParams;
export type ChatParamKey = string;

export interface ParameterDefinition {
  key: ChatParamKey;
  type: "number" | "boolean" | "textarea";
  label: () => string;
  description: () => string;
  min?: number;
  max?: number;
  step?: number;
  defaultValue?: number | boolean;
  placeholder?: () => string;
  dependsOn?: ChatParamKey;
  resetKeys?: ChatParamKey[];
}

/**
 * Message type that wraps ChatMessageResponse with streaming state
 * This unifies backend response and frontend streaming state
 */
export type Message = Omit<ChatMessageResponse, "parts"> & {
  parts: MessagePart[];
  isStreaming?: boolean;
  /** In-memory proof that this partial belongs to a failed local action; never serialized. */
  localPartialFailure?: { sessionId: SessionId; actionId: ActionId };
};

export interface ChatTreeNode {
  message: Message;
  children: ChatTreeNode[];
}

export type ChatTreeNodeMap = Map<MessageId, ChatTreeNode>;

export interface ChatTree {
  roots: ChatTreeNode[];
  nodeMap: ChatTreeNodeMap;
  flatMessages?: Message[];
  latestLeafId?: MessageId | null;
}

export const createTemporaryMessageId = (): MessageId => {
  // Use UUID v7 for time-ordered message IDs (consistent with backend)
  return parseMessageId(uuidv7());
};

export const createUserMessage = (content: string, parentChatMessageId: MessageId | null = null): Message => {
  const trimmed = content.trim();
  return {
    id: createTemporaryMessageId(),
    role: MESSAGE_ROLE.USER,
    parts: [{ type: "text", text: trimmed } satisfies TextPart],
    session_id: null,
    user_id: null,
    parent_chat_message_id: parentChatMessageId,
    created_at: new Date().toISOString(),
    isStreaming: false,
  };
};

export const createAssistantMessage = (id: MessageId, parentChatMessageId: MessageId | null = null): Message => ({
  id,
  role: MESSAGE_ROLE.ASSISTANT,
  parts: [],
  session_id: null,
  user_id: null,
  parent_chat_message_id: parentChatMessageId,
  created_at: new Date().toISOString(),
  isStreaming: true,
});

export const createMessageWithRole = (
  content: string,
  role: MessageRole,
  parentChatMessageId: MessageId | null = null,
  attachmentParts?: RenderableAttachmentPart[],
): Message => {
  const trimmed = content.trim();
  const textPart: TextPart = { type: "text", text: trimmed };
  const parts = attachmentParts && attachmentParts.length > 0 ? [textPart, ...attachmentParts] : [textPart];
  return {
    id: createTemporaryMessageId(),
    role,
    parts,
    session_id: null,
    user_id: null,
    parent_chat_message_id: parentChatMessageId,
    created_at: new Date().toISOString(),
    isStreaming: false,
  };
};
