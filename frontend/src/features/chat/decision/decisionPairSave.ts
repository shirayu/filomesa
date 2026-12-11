import { MESSAGE_ROLE } from "@/types/api/contracts.gen";
import type { ChatMessageResponse, DecisionInputPart, DecisionOutputPart } from "@/types/api/types.gen";
import type { Message, RenderableImagePart } from "@/types/chat";
import type { ChatBoundaryKey, MessageId, SessionId } from "@/types/semantic-types.gen";

/**
 * Everything the save of one Decision request/result pair depends on, captured before inference.
 * The pair is always parented on `parentMessageId`; a late result never reads the currently selected
 * session or branch.
 */
export interface DecisionExecutionSnapshot {
  boundaryKey: ChatBoundaryKey;
  sessionId: SessionId | undefined;
  isTempMode: boolean;
  /** Active-branch messages at submission time, sent unchanged so the save payload matches persisted history. */
  branchMessages: Message[];
  parentMessageId: MessageId | null;
  userMessageId: MessageId;
  assistantMessageId: MessageId;
  createdAt: string;
  assistantCreatedAt: string;
}

export interface DecisionPairMessages {
  user: Message;
  assistant: Message;
}

export const buildDecisionPairMessages = ({
  snapshot,
  input,
  output,
  imageParts,
}: {
  snapshot: DecisionExecutionSnapshot;
  input: DecisionInputPart;
  output: DecisionOutputPart;
  imageParts: RenderableImagePart[];
}): DecisionPairMessages => ({
  user: {
    id: snapshot.userMessageId,
    role: MESSAGE_ROLE.USER,
    parts: [input, ...imageParts],
    session_id: null,
    user_id: null,
    parent_chat_message_id: snapshot.parentMessageId,
    created_at: snapshot.createdAt,
    isStreaming: false,
  },
  assistant: {
    id: snapshot.assistantMessageId,
    role: MESSAGE_ROLE.ASSISTANT,
    parts: [output],
    session_id: null,
    user_id: null,
    parent_chat_message_id: snapshot.userMessageId,
    created_at: snapshot.assistantCreatedAt,
    isStreaming: false,
  },
});

/** Stable-ID readback: a committed pair is adopted only when both messages are present exactly once. */
export const findSavedDecisionPair = (
  pair: DecisionPairMessages,
  savedMessages: readonly ChatMessageResponse[] | undefined,
): { user: ChatMessageResponse; assistant: ChatMessageResponse } | null => {
  const find = (id: MessageId | null | undefined) => {
    const matches = (savedMessages ?? []).filter((saved) => saved.id === id);
    return matches.length === 1 ? matches[0] : null;
  };
  const user = find(pair.user.id);
  const assistant = find(pair.assistant.id);
  return user && assistant ? { user, assistant } : null;
};
