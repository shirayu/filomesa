import type { ChatPortableDocument, ExportFormatVersion, SaveChatMessageRequest } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import { type MessageId, type SessionId, trustedSessionRevision } from "@/types/semantic-types.gen";
import { buildCreateChatSessionRequest } from "../sessions/savePayload";

export type FallbackChatHistoryExport = Omit<ChatPortableDocument, "messages" | "session"> & {
  session: Omit<ChatPortableDocument["session"], "id" | "user_id"> & {
    id: SessionId | null;
    user_id: null;
  };
  messages: FallbackExportMessage[];
};

type FallbackExportMessage = Omit<
  SaveChatMessageRequest,
  "id" | "session_id" | "user_id" | "parent_chat_message_id"
> & {
  id: MessageId;
  session_id: null;
  user_id: null;
  parent_chat_message_id: MessageId | null;
};
export type ExportMessage = ChatPortableDocument["messages"][number] | FallbackExportMessage;
export type ExportDocument = Omit<ChatPortableDocument, "messages" | "session"> & {
  session: ChatPortableDocument["session"] | FallbackChatHistoryExport["session"];
  messages: ExportMessage[];
};

export const buildFallbackExportData = (
  messages: Message[],
  preferredTitle?: string | null,
  sessionId?: SessionId | null,
): FallbackChatHistoryExport => {
  const savePayload = buildCreateChatSessionRequest(messages, preferredTitle);
  const chatMessages: FallbackExportMessage[] = savePayload.messages.map((msg) => {
    if (!msg.id) {
      throw new Error("Temporary export message is missing an ID");
    }
    return {
      id: msg.id,
      role: msg.role,
      parts: msg.parts,
      session_id: null,
      user_id: null,
      parent_chat_message_id: msg.parent_chat_message_id ?? null,
      created_at: msg.created_at || new Date().toISOString(),
      generation_request: msg.generation_request ?? null,
      generation_result: msg.generation_result ?? null,
      generation_telemetry: msg.generation_telemetry ?? null,
      continuation_source_message_id: msg.continuation_source_message_id ?? null,
      edited_source_message_id: msg.edited_source_message_id ?? null,
    };
  });

  const FORMAT_VERSION: ExportFormatVersion = "5.0";
  return {
    export_info: {
      format_version: FORMAT_VERSION,
      exported_at: new Date().toISOString(),
    },
    session: {
      id: sessionId ?? null,
      title: preferredTitle || "Untitled Chat",
      user_id: null,
      created_at: new Date().toISOString(),
      last_activity: new Date().toISOString(),
      revision: trustedSessionRevision(1),
      metadata: null,
    },
    messages: chatMessages,
    total_count: chatMessages.length,
    workflow_execution_history: {
      entries: [],
      next_cursor: null,
    },
  };
};
