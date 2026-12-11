import { v7 as uuidv7 } from "uuid";
import { makeMessageKey } from "@/features/chat/messages/components/messageItemUtils";
import type { ChatMessageResponse } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import { createTemporaryMessageId } from "@/types/chat";
import { type MessageId, type PartId, parsePartId } from "@/types/semantic-types.gen";

type CopyIdFactory = {
  createMessageId: () => MessageId;
  createPartId: () => PartId;
};

const defaultCopyIdFactory: CopyIdFactory = {
  createMessageId: createTemporaryMessageId,
  createPartId: () => parsePartId(uuidv7()),
};

const createUniqueId = <Identifier extends string>(
  usedIds: Set<Identifier>,
  createId: () => Identifier,
  errorCode: string,
): Identifier => {
  for (let attempt = 0; attempt < 100; attempt += 1) {
    const id = createId();
    if (!usedIds.has(id)) {
      usedIds.add(id);
      return id;
    }
  }
  throw new Error(errorCode);
};

const cloneMessageParts = (
  message: Message,
  idFactory: CopyIdFactory,
): { parts: Message["parts"]; generationTelemetry: Message["generation_telemetry"] } => {
  const usedPartIds = new Set<PartId>();
  const partIdMap = new Map<string, PartId>();
  const parts = message.parts.map((part) => {
    const sourcePartKey = "id" in part ? part.id : undefined;
    const shouldAssignPartId =
      sourcePartKey !== undefined ||
      part.type === "image" ||
      part.type === "input_audio" ||
      part.type === "text_attachment" ||
      part.type === "output_audio";
    if (!shouldAssignPartId) return { ...part };

    const clonedPartId = createUniqueId(usedPartIds, idFactory.createPartId, "EDIT_COPY_PART_ID_COLLISION");
    if (sourcePartKey !== undefined) partIdMap.set(String(sourcePartKey), clonedPartId);
    return { ...part, id: clonedPartId };
  });

  const telemetry = message.generation_telemetry;
  if (!telemetry) return { parts, generationTelemetry: telemetry };

  const partTelemetry = telemetry.part_telemetry
    ? Object.fromEntries(
        Object.entries(telemetry.part_telemetry).flatMap(([sourcePartKey, value]) => {
          const clonedPartId = partIdMap.get(sourcePartKey);
          return clonedPartId ? [[clonedPartId, value]] : [];
        }),
      )
    : null;
  const transitionTelemetry = telemetry.transition_telemetry
    ? telemetry.transition_telemetry.map((transition) => ({
        ...transition,
        from_part_id:
          transition.from_part_id === undefined || transition.from_part_id === null
            ? transition.from_part_id
            : (partIdMap.get(String(transition.from_part_id)) ?? null),
        to_part_id:
          transition.to_part_id === undefined || transition.to_part_id === null
            ? transition.to_part_id
            : (partIdMap.get(String(transition.to_part_id)) ?? null),
      }))
    : null;

  return {
    parts,
    generationTelemetry: {
      ...telemetry,
      part_telemetry: Object.keys(partTelemetry ?? {}).length > 0 ? partTelemetry : null,
      transition_telemetry: transitionTelemetry && transitionTelemetry.length > 0 ? transitionTelemetry : null,
    },
  };
};

export const buildCopiedDescendantMessages = (
  siblingMessage: Message,
  descendants: readonly Message[],
  reservedMessageIds: ReadonlySet<MessageId> = new Set(),
  idFactory: CopyIdFactory = defaultCopyIdFactory,
): Message[] => {
  if (!siblingMessage.id) throw new Error("EDIT_COPY_SIBLING_ID_MISSING");

  const usedMessageIds = new Set(reservedMessageIds);
  usedMessageIds.add(siblingMessage.id);
  let parentMessageId = siblingMessage.id;

  return descendants.map((sourceMessage) => {
    if (!sourceMessage.id) throw new Error("EDIT_COPY_SOURCE_ID_MISSING");
    const copiedMessageId = createUniqueId(usedMessageIds, idFactory.createMessageId, "EDIT_COPY_MESSAGE_ID_COLLISION");
    const clonedParts = cloneMessageParts(sourceMessage, idFactory);
    // lint: domain-spread-allow - same-context edit subtree copy preserves descendant metadata
    const copiedMessage: Message = {
      ...sourceMessage,
      id: copiedMessageId,
      session_id: null,
      user_id: null,
      parent_chat_message_id: parentMessageId,
      parts: clonedParts.parts,
      generation_telemetry: clonedParts.generationTelemetry,
      continuation_source_message_id: null,
      edited_source_message_id: null,
      deleted_source_message_id: null,
      isStreaming: false,
    };
    parentMessageId = copiedMessageId;
    return copiedMessage;
  });
};

const findUniqueSavedCandidate = (
  targetMessage: Message,
  savedMessages: ChatMessageResponse[],
  expectedParentId: MessageId | null = targetMessage.parent_chat_message_id ?? null,
): ChatMessageResponse | null => {
  const targetKey = makeMessageKey(targetMessage, expectedParentId);
  const candidates = savedMessages.filter((savedMessage) => makeMessageKey(savedMessage) === targetKey);
  if (candidates.length !== 1) return null;
  return candidates[0] ?? null;
};

const hasUniqueCanonicalIds = (savedMessages: readonly ChatMessageResponse[]): boolean => {
  const savedIds = new Set<MessageId>();
  for (const savedMessage of savedMessages) {
    if (!savedMessage.id || savedIds.has(savedMessage.id)) return false;
    savedIds.add(savedMessage.id);
  }
  return true;
};

const findCanonicalMessageBatch = (
  requestedMessages: readonly Message[],
  savedMessages: readonly ChatMessageResponse[],
): Map<MessageId, ChatMessageResponse> | null => {
  const canonicalByOptimisticId = new Map<MessageId, ChatMessageResponse>();
  for (const requestedMessage of requestedMessages) {
    if (!requestedMessage.id) return null;
    const requestedParentId = requestedMessage.parent_chat_message_id;
    const expectedParentId = requestedParentId
      ? (canonicalByOptimisticId.get(requestedParentId)?.id ?? requestedParentId)
      : null;
    const canonicalMessage = findUniqueSavedCandidate(requestedMessage, [...savedMessages], expectedParentId);
    if (!canonicalMessage || canonicalByOptimisticId.has(requestedMessage.id)) return null;
    canonicalByOptimisticId.set(requestedMessage.id, canonicalMessage);
  }
  return canonicalByOptimisticId;
};

const hasOnlyKnownCanonicalIds = (
  savedMessages: readonly ChatMessageResponse[],
  knownMessageIds: ReadonlySet<MessageId>,
  canonicalMessages: ReadonlyMap<MessageId, ChatMessageResponse>,
): boolean => {
  const allowedIds = new Set([...knownMessageIds, ...[...canonicalMessages.values()].map((message) => message.id)]);
  return !savedMessages.some((message) => !allowedIds.has(message.id));
};

const hasExpectedCanonicalParents = (
  requestedMessages: readonly Message[],
  canonicalMessages: ReadonlyMap<MessageId, ChatMessageResponse>,
): boolean => {
  for (const requestedMessage of requestedMessages) {
    const canonicalMessage = canonicalMessages.get(requestedMessage.id!);
    if (!canonicalMessage) return false;
    const requestedParentId = requestedMessage.parent_chat_message_id;
    const expectedParentId = requestedParentId ? canonicalMessages.get(requestedParentId)?.id : null;
    if ((canonicalMessage.parent_chat_message_id ?? null) !== (expectedParentId ?? requestedParentId ?? null))
      return false;
  }
  return true;
};

const validateCanonicalMessageBatch = (
  requestedMessages: readonly Message[],
  savedMessages: readonly ChatMessageResponse[],
  knownMessageIds: ReadonlySet<MessageId>,
): ChatMessageResponse[] | null => {
  if (!hasUniqueCanonicalIds(savedMessages)) return null;
  const canonicalMessages = findCanonicalMessageBatch(requestedMessages, savedMessages);
  if (!canonicalMessages || !hasOnlyKnownCanonicalIds(savedMessages, knownMessageIds, canonicalMessages)) return null;
  if (!hasExpectedCanonicalParents(requestedMessages, canonicalMessages)) return null;
  return requestedMessages.map((message) => canonicalMessages.get(message.id!)!);
};

export const applySavedCanonicalMessages = (
  requestedMessages: readonly Message[],
  savedMessages: ChatMessageResponse[] | undefined,
  knownMessageIds: ReadonlySet<MessageId>,
  applyCanonicalMessage: (optimisticId: MessageId, message: ChatMessageResponse) => void,
): ChatMessageResponse[] | null => {
  if (!savedMessages) return null;
  const canonicalMessages = validateCanonicalMessageBatch(requestedMessages, savedMessages, knownMessageIds);
  if (!canonicalMessages) return null;
  requestedMessages.forEach((message, index) => {
    const canonicalMessage = canonicalMessages[index];
    if (message.id && canonicalMessage) applyCanonicalMessage(message.id, canonicalMessage);
  });
  return canonicalMessages;
};
