import type { ChatMessageResponse } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";
import { buildChatTreeFromApiMessages, buildChatTreeFromMessages } from "../messages/tree/builders";
import { findLatestLeafId } from "../messages/tree/selectors/traversal";
import type { SettledSessionHistoryView } from "../sessions/chatHistoryQueryTypes";
import type { RemotePresentationGraphShapeKind } from "./remotePresentationContract";
import { preservesRetainedPartialContent } from "./retainedPartialContent";

export type RemotePresentationDisplayHint =
  | { readonly kind: "sibling-added"; readonly targetMessageId: MessageId }
  | { readonly kind: "generic" };

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

const isStructurallyEqual = (left: unknown, right: unknown): boolean => {
  if (Object.is(left, right)) {
    return true;
  }
  if (Array.isArray(left) || Array.isArray(right)) {
    return (
      Array.isArray(left) &&
      Array.isArray(right) &&
      left.length === right.length &&
      left.every((value, index) => isStructurallyEqual(value, right[index]))
    );
  }
  if (!isRecord(left) || !isRecord(right)) {
    return false;
  }
  const leftKeys = Object.keys(left);
  const rightKeys = Object.keys(right);
  return (
    leftKeys.length === rightKeys.length &&
    leftKeys.every((key) => Object.hasOwn(right, key) && isStructurallyEqual(left[key], right[key]))
  );
};

const presentationPayload = (message: Message | ChatMessageResponse) => ({
  id: message.id,
  role: message.role,
  parts: message.parts,
  session_id: message.session_id,
  user_id: message.user_id,
  parent_chat_message_id: message.parent_chat_message_id,
  continuation_source_message_id: message.continuation_source_message_id,
  deleted_source_message_id: message.deleted_source_message_id,
  edited_source_message_id: message.edited_source_message_id,
  created_at: message.created_at,
  generation_request: message.generation_request,
  generation_result: message.generation_result,
  generation_telemetry: message.generation_telemetry,
});

const indexMessages = <TMessage extends Message | ChatMessageResponse>(
  messages: readonly TMessage[],
): Map<MessageId, TMessage> | null => {
  const indexed = new Map<MessageId, TMessage>();
  for (const message of messages) {
    if (message.id === null || indexed.has(message.id)) {
      return null;
    }
    indexed.set(message.id, message);
  }
  return indexed;
};

const preservesVisibleMessages = (
  visibleById: ReadonlyMap<MessageId, Message>,
  incomingById: ReadonlyMap<MessageId, ChatMessageResponse>,
): boolean => {
  for (const [messageId, visibleMessage] of visibleById) {
    const incomingMessage = incomingById.get(messageId);
    if (
      incomingMessage === undefined ||
      !isStructurallyEqual(presentationPayload(visibleMessage), presentationPayload(incomingMessage))
    ) {
      return false;
    }
  }
  return true;
};

const appendedIdsFormOneDescendantPath = (
  visibleLatestLeafId: MessageId,
  incomingLatestLeafId: MessageId,
  visibleById: ReadonlyMap<MessageId, Message>,
  incomingById: ReadonlyMap<MessageId, ChatMessageResponse>,
): boolean => {
  const appendedIds = new Set([...incomingById.keys()].filter((messageId) => !visibleById.has(messageId)));
  if (appendedIds.size === 0) {
    return false;
  }

  const pathIds = new Set<MessageId>();
  let cursor: MessageId | null = incomingLatestLeafId;
  while (cursor !== visibleLatestLeafId) {
    if (cursor === null || pathIds.has(cursor) || !appendedIds.has(cursor)) {
      return false;
    }
    pathIds.add(cursor);
    cursor = incomingById.get(cursor)?.parent_chat_message_id ?? null;
  }

  return pathIds.size === appendedIds.size;
};

const activeBranchIds = (
  activeMessageId: MessageId | null,
  visibleById: ReadonlyMap<MessageId, Message>,
): Set<MessageId> | null => {
  if (activeMessageId === null) {
    return null;
  }

  const branchIds = new Set<MessageId>();
  let cursor: MessageId | null = activeMessageId;
  while (cursor !== null) {
    if (branchIds.has(cursor)) {
      return null;
    }
    const message = visibleById.get(cursor);
    if (message === undefined) {
      return null;
    }
    branchIds.add(cursor);
    cursor = message.parent_chat_message_id;
  }
  return branchIds;
};

/** A failed local partial is protected until the same action preserves it on the settled branch. */
export const hasRetainedPartialHistoryFallback = (
  visibleMessages: readonly Message[] | undefined,
  activeMessageId: MessageId | null,
  historyData: SettledSessionHistoryView,
): boolean => {
  if (!visibleMessages?.length || !historyData.runtime_history) return false;
  const retained = visibleMessages.filter((message) => message.localPartialFailure !== undefined);
  if (retained.length === 0) return false;
  const visibleById = new Map(visibleMessages.map((message) => [message.id, message]));
  const incomingById = new Map(historyData.runtime_history.messages.map((message) => [message.id, message]));
  const incomingSelection = historyData.runtime_history.selection;
  const selectedId = incomingSelection.kind === "empty" ? null : incomingSelection.message_id;
  const incomingBranchIds = new Set<MessageId>();
  let incomingCursor = selectedId;
  while (incomingCursor !== null && !incomingBranchIds.has(incomingCursor)) {
    incomingBranchIds.add(incomingCursor);
    incomingCursor = incomingById.get(incomingCursor)?.parent_chat_message_id ?? null;
  }
  const visibleBranch = activeBranchIds(activeMessageId, visibleById);

  return retained.some((message) => {
    const proof = message.localPartialFailure;
    const settledAction = historyData.runtime_history?.action_settlement;
    const canonical = incomingById.get(message.id);
    return (
      proof === undefined ||
      proof.sessionId !== historyData.session.id ||
      settledAction?.action_id !== proof.actionId ||
      !visibleBranch?.has(message.id) ||
      !incomingBranchIds.has(message.id) ||
      canonical === undefined ||
      canonical.parent_chat_message_id !== message.parent_chat_message_id ||
      canonical.role !== message.role ||
      !preservesRetainedPartialContent(message.parts, canonical.parts)
    );
  });
};

const addedIdsFormOnePathFromParent = (
  parentId: MessageId | null,
  incomingLatestLeafId: MessageId,
  addedIds: ReadonlySet<MessageId>,
  incomingById: ReadonlyMap<MessageId, ChatMessageResponse>,
): boolean => {
  const pathIds = new Set<MessageId>();
  let cursor: MessageId | null = incomingLatestLeafId;
  while (cursor !== parentId) {
    if (cursor === null || pathIds.has(cursor) || !addedIds.has(cursor)) {
      return false;
    }
    pathIds.add(cursor);
    cursor = incomingById.get(cursor)?.parent_chat_message_id ?? null;
  }
  return pathIds.size === addedIds.size;
};

/**
 * Produces the narrow contextual hint used while a settled snapshot remains pending. A target is
 * available only when all incoming additions form one canonical path rooted beside a message on
 * the currently displayed branch. The hint never changes the applied tree or authorizes apply.
 */
export const deriveRemotePresentationDisplayHint = (
  visibleMessages: readonly Message[] | undefined,
  incomingMessages: readonly ChatMessageResponse[],
  activeMessageId: MessageId | null,
): RemotePresentationDisplayHint => {
  if (visibleMessages === undefined || visibleMessages.length === 0 || incomingMessages.length === 0) {
    return { kind: "generic" };
  }

  const visibleById = indexMessages(visibleMessages);
  const incomingById = indexMessages(incomingMessages);
  if (visibleById === null || incomingById === null || incomingById.size <= visibleById.size) {
    return { kind: "generic" };
  }
  if (!preservesVisibleMessages(visibleById, incomingById)) {
    return { kind: "generic" };
  }

  const branchIds = activeBranchIds(activeMessageId, visibleById);
  const incomingLatestLeafId = findLatestLeafId(buildChatTreeFromApiMessages([...incomingMessages]));
  if (branchIds === null || incomingLatestLeafId === null) {
    return { kind: "generic" };
  }

  const addedIds = new Set([...incomingById.keys()].filter((messageId) => !visibleById.has(messageId)));
  const addedRoots = [...addedIds].filter((messageId) => {
    const parentId = incomingById.get(messageId)?.parent_chat_message_id ?? null;
    return parentId === null || !addedIds.has(parentId);
  });
  if (addedRoots.length !== 1) {
    return { kind: "generic" };
  }

  const addedRoot = incomingById.get(addedRoots[0]!);
  if (addedRoot === undefined) {
    return { kind: "generic" };
  }
  const parentId = addedRoot.parent_chat_message_id;
  const targetMessageId = [...branchIds].find(
    (messageId) => visibleById.get(messageId)?.parent_chat_message_id === parentId,
  );
  if (
    targetMessageId === undefined ||
    !addedIdsFormOnePathFromParent(parentId, incomingLatestLeafId, addedIds, incomingById)
  ) {
    return { kind: "generic" };
  }

  return { kind: "sibling-added", targetMessageId };
};

/**
 * Classifies the only remote graph shapes that may replace the visible tree without an explicit
 * apply. Existing visible messages must be byte-for-byte equivalent at their API presentation
 * boundary, and every new message must form one path below the active visible latest leaf.
 */
export const classifyRemotePresentationGraphShape = (
  visibleMessages: readonly Message[] | undefined,
  incomingMessages: readonly ChatMessageResponse[],
  activeMessageId: MessageId | null,
): RemotePresentationGraphShapeKind => {
  if (visibleMessages === undefined || incomingMessages.length === 0) {
    return "other";
  }

  const incomingById = indexMessages(incomingMessages);
  if (incomingById === null) {
    return "other";
  }
  const incomingLatestLeafId = findLatestLeafId(buildChatTreeFromApiMessages([...incomingMessages]));
  if (incomingLatestLeafId === null) {
    return "other";
  }
  if (visibleMessages.length === 0) {
    return "initial-hydration";
  }

  const visibleById = indexMessages(visibleMessages);
  if (visibleById === null || incomingById.size <= visibleById.size) {
    return "other";
  }
  const visibleLatestLeafId = findLatestLeafId(buildChatTreeFromMessages([...visibleMessages]));
  if (visibleLatestLeafId === null || activeMessageId !== visibleLatestLeafId) {
    return "other";
  }
  if (!preservesVisibleMessages(visibleById, incomingById)) {
    return "other";
  }
  return appendedIdsFormOneDescendantPath(visibleLatestLeafId, incomingLatestLeafId, visibleById, incomingById)
    ? "identity-preserving-descendant-append"
    : "other";
};
