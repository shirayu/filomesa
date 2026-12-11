import { CHAT_ERROR_CODE } from "@/types/api/contracts.gen";
import { createTemporaryMessageId, type Message } from "@/types/chat";
import { type MessageId, parseMessageId } from "@/types/semantic-types.gen";
import { ChatImportError } from "./chatImportError";
import type { ImportedChatMessage } from "./chatImportSchema";
import { PARENT_CHAT_MESSAGE_ID_MISSING } from "./chatImportSchema";

/**
 * Normalize a raw imported message to the v4 (parts-only) shape.
 *
 * `parts` is the sole source of truth: when present and non-empty it is used as-is,
 * and any `text_content` in the raw file (v3) is ignored and discarded — it was a
 * search-index value derived from parts, not authoritative content, and is never
 * read back on import. Only v2 files (no `parts`, just a `content` string) fall
 * back to constructing a single text part from `content`.
 */
export const normalizeImportedMessage = (msg: unknown): Record<string, unknown> => {
  if (!isRecord(msg)) {
    throw new ChatImportError("Invalid message: expected an object", CHAT_ERROR_CODE.IMPORT_INVALID_FORMAT);
  }
  const raw = msg;
  const { text_content: _textContent, ...rest } = raw;
  const parts =
    Array.isArray(raw.parts) && raw.parts.length > 0
      ? raw.parts
      : [{ type: "text", text: typeof raw.content === "string" ? raw.content : "" }];
  return {
    ...rest,
    parts,
    parent_chat_message_id:
      "parent_chat_message_id" in raw ? raw.parent_chat_message_id : PARENT_CHAT_MESSAGE_ID_MISSING,
    generation_request: raw.generation_request ?? null,
    generation_result: raw.generation_result ?? null,
    generation_telemetry: raw.generation_telemetry ?? null,
    continuation_source_message_id: raw.continuation_source_message_id ?? null,
    edited_source_message_id: raw.edited_source_message_id ?? null,
  };
};

export const validateUniqueImportedMessageIds = (messages: ImportedChatMessage[]): void => {
  const seenMessageIds = new Set<MessageId>();
  for (const message of messages) {
    if (message.id === null) continue;
    // lint: closed-contract-boundary-exempt - re-validates the already-branded MessageId parsed by zImportedChatMessage
    const normalizedId = parseMessageId(message.id);
    if (seenMessageIds.has(normalizedId)) {
      throw new ChatImportError(`Duplicate message id found: ${normalizedId}`, CHAT_ERROR_CODE.IMPORT_INVALID_FORMAT);
    }
    seenMessageIds.add(normalizedId);
  }
};

/**
 * Materialize temp IDs for id-less imported messages, then resolve every
 * message's parent reference against the materialized ids:
 *
 * - A `parent_chat_message_id` that was entirely absent from the raw import
 *   (see `PARENT_CHAT_MESSAGE_ID_MISSING`) falls back to the previous message
 *   in array order (the first message in the array has no previous message
 *   and stays root, i.e. `null`). This is a best-effort approximation of the
 *   intended parent, not a semantic reconstruction of branch structure.
 * - An explicit `null` is preserved as a deliberate root marker.
 * - Any other `parent_chat_message_id` is passed through unchanged; it is the
 *   backend's job (`validate_parent_relationships`) to reject references that
 *   resolve to no message id in the saved batch.
 */
export const materializeTempImportMessages = (messages: ImportedChatMessage[]): Message[] => {
  validateUniqueImportedMessageIds(messages);
  const reservedMessageIds = new Set<MessageId>();
  for (const message of messages) {
    if (message.id !== null) {
      reservedMessageIds.add(message.id);
    }
  }

  const materializedIds: MessageId[] = messages.map((message) => {
    if (message.id !== null) {
      return message.id;
    }

    let id = createTemporaryMessageId();
    while (reservedMessageIds.has(id)) {
      id = createTemporaryMessageId();
    }
    reservedMessageIds.add(id);
    return id;
  });

  return messages.map((message, index) => {
    const materializedId = materializedIds[index];
    const previousMessageId = index > 0 ? materializedIds[index - 1] : null;
    const resolvedParentId = resolveParentChatMessageId(message.parent_chat_message_id, previousMessageId);
    // lint: domain-spread-allow - same-context temp import materializes a nullable imported message into an ID-bearing Message
    return {
      ...message,
      id: materializedId,
      parent_chat_message_id: resolvedParentId,
      isStreaming: false,
    };
  });
};

const resolveParentChatMessageId = (
  parentChatMessageId: ImportedChatMessage["parent_chat_message_id"],
  previousMessageId: MessageId | null,
): MessageId | null => {
  if (parentChatMessageId === PARENT_CHAT_MESSAGE_ID_MISSING) {
    return previousMessageId;
  }
  return parentChatMessageId;
};

const isRecord = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === "object" && !Array.isArray(value);
