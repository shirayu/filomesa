import * as z from "zod";
import type { ChatPortableImportDocument } from "@/types/api/types.gen";
import {
  zChatPortableImportDocumentMessage,
  zChatPortableImportDocumentSession,
  zExportInfo,
  zListWorkflowExecutionLogsResponse,
} from "@/types/api/zod.gen";
import type { MessageId, SessionId, UserId } from "@/types/semantic-types.gen";

/**
 * Session/message identity for imported documents, relaxed from the
 * generated zChatPortableImportDocumentSession/Message (which mirror the
 * import-only ChatPortableImportDocument contract owned by
 * filomesa/presentation/schemas/export.py). Temp-chat exports (no saved
 * session) legitimately carry `id`/`user_id: null` for the session and
 * `id`/`session_id`/`user_id: null` for each message (see useChatExport.ts
 * buildFallbackExportData). TOML serialization additionally omits
 * null-valued keys entirely, so the fields arrive as `undefined` rather
 * than `null`; `.nullish().transform()` normalizes both to `null`.
 * Import never reads these identity fields back, so they must not be
 * required here. The generated schema already makes created_at/last_activity
 * and workflow_execution_history optional per the backend contract.
 *
 * session.created_at/last_activity additionally fall back to the moment of
 * import (rather than null) when omitted: the import save path never sends
 * these back to the server, so any concrete timestamp is safe, and a real
 * timestamp keeps them meaningful for display rather than null forever.
 * messages[].created_at instead falls back to null, matching the nullable
 * Message.created_at contract UI code already handles.
 */
const importedAtIsoString = (): string => new Date().toISOString();

/**
 * Sentinel written by `normalizeImportedMessage` into `parent_chat_message_id` when the
 * raw imported message has no such key at all (as opposed to an explicit `null`).
 * `materializeTempImportMessages` resolves this to the previous message's materialized
 * id (array-order fallback); an explicit `null` is preserved as a deliberate root marker.
 */
export const PARENT_CHAT_MESSAGE_ID_MISSING = "__import_parent_chat_message_id_missing__";

const zImportedChatSession = zChatPortableImportDocumentSession.extend({
  id: zChatPortableImportDocumentSession.shape.id.nullish().transform((v) => v ?? null),
  user_id: zChatPortableImportDocumentSession.shape.user_id.nullish().transform((v) => v ?? null),
  created_at: zChatPortableImportDocumentSession.shape.created_at.transform((v) => v ?? importedAtIsoString()),
  last_activity: zChatPortableImportDocumentSession.shape.last_activity.transform((v) => v ?? importedAtIsoString()),
});

const zImportedChatMessage = zChatPortableImportDocumentMessage.extend({
  id: zChatPortableImportDocumentMessage.shape.id.nullish().transform((v) => v ?? null),
  session_id: zChatPortableImportDocumentMessage.shape.session_id.nullish().transform((v) => v ?? null),
  user_id: zChatPortableImportDocumentMessage.shape.user_id.nullish().transform((v) => v ?? null),
  created_at: zChatPortableImportDocumentMessage.shape.created_at.transform((v) => v ?? null),
  parent_chat_message_id: z.union([
    zChatPortableImportDocumentMessage.shape.parent_chat_message_id,
    z.literal(PARENT_CHAT_MESSAGE_ID_MISSING),
  ]),
});

export type ImportedChatMessage = z.infer<typeof zImportedChatMessage> & {
  id: MessageId | null;
  session_id: SessionId | null;
  user_id: UserId | null;
  parent_chat_message_id: MessageId | null | typeof PARENT_CHAT_MESSAGE_ID_MISSING;
};

const EMPTY_WORKFLOW_EXECUTION_HISTORY = { entries: [], next_cursor: null };

export const zImportedChatPortableDocument = z.object({
  export_info: zExportInfo,
  session: zImportedChatSession,
  messages: z.array(zImportedChatMessage),
  workflow_execution_history: zListWorkflowExecutionLogsResponse
    .nullish()
    .transform((v) => v ?? EMPTY_WORKFLOW_EXECUTION_HISTORY),
});

/**
 * Parsed import document shape: identical to the generated
 * ChatPortableImportDocument except the nullable identity fields used by
 * temp-chat exports.
 */
export type ImportedChatPortableDocument = Omit<ChatPortableImportDocument, "session" | "messages"> & {
  session: Omit<ChatPortableImportDocument["session"], "id" | "user_id"> & {
    id: ChatPortableImportDocument["session"]["id"] | null;
    user_id: ChatPortableImportDocument["session"]["user_id"] | null;
  };
  messages: ImportedChatMessage[];
};
