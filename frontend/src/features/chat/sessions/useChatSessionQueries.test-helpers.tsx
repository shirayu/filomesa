import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { I18nextProvider } from "react-i18next";
import { MemoryRouter } from "react-router";
import i18n from "@/lib/i18n";
import { testLabelToUuid } from "@/test/utils/semantic-type-builders";
import type {
  ChatMessageResponse,
  ChatSessionListResponse,
  ChatSessionResponse,
  RuntimeHistorySettledResponse,
} from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import {
  parseMessageId,
  parseSessionId,
  parseUserId,
  trustedSessionRevision,
  trustedSettlementGeneration,
} from "@/types/semantic-types.gen";
import type { ChatHistoryResponse } from "./chatHistoryQueryTypes";

export const baseTimestamp = "2024-01-01T00:00:00Z";

const testSessionId = (label: string) => parseSessionId(testLabelToUuid(label));
const testUserId = (label: string) => parseUserId(testLabelToUuid(label));
const testMessageId = (label: string) => parseMessageId(testLabelToUuid(label));

export const createTestSession = (
  overrides: Partial<Omit<ChatSessionResponse, "id" | "user_id">> & { id?: string; user_id?: string } = {},
): ChatSessionResponse => ({
  id: testSessionId(overrides.id ?? "session-1"),
  user_id: testUserId(overrides.user_id ?? "user-1"),
  title: overrides.title ?? "Session Title",
  created_at: overrides.created_at ?? baseTimestamp,
  last_activity: overrides.last_activity ?? baseTimestamp,
  revision: trustedSessionRevision(1),
});

type TestCreateMessageOverrides = Omit<Partial<Message>, "id" | "session_id" | "user_id" | "parent_chat_message_id"> & {
  text?: string;
  id?: string;
  session_id?: string;
  user_id?: string;
  parent_chat_message_id?: string | null;
};

export const createTestMessage = (overrides: TestCreateMessageOverrides = {}): Message => {
  const { text, ...rest } = overrides;
  const resolvedText = text ?? "Hello";
  return {
    id: testMessageId(rest.id ?? "message-1"),
    role: rest.role ?? "user",
    parts: rest.parts ?? [{ type: "text", text: resolvedText }],
    session_id: testSessionId(rest.session_id ?? "session-1"),
    user_id: testUserId(rest.user_id ?? "user-1"),
    parent_chat_message_id: rest.parent_chat_message_id ? testMessageId(rest.parent_chat_message_id) : null,
    created_at: rest.created_at ?? baseTimestamp,
    generation_request: rest.generation_request ?? undefined,
    generation_result: rest.generation_result ?? undefined,
    generation_telemetry: rest.generation_telemetry ?? undefined,
    isStreaming: rest.isStreaming ?? false,
  };
};

export const messageToResponse = (message: Message): ChatMessageResponse => ({
  id: message.id,
  role: message.role,
  parts: message.parts,
  session_id: message.session_id,
  user_id: message.user_id,
  parent_chat_message_id: message.parent_chat_message_id,
  created_at: message.created_at,
  generation_request: message.generation_request ?? null,
  generation_result: message.generation_result ?? null,
  generation_telemetry: message.generation_telemetry ?? null,
});

export const createHistoryResponse = (
  messages: Message[],
  overrides: Partial<ChatHistoryResponse> = {},
): ChatHistoryResponse => ({
  export_info: overrides.export_info ?? { format_version: "2.0", exported_at: "2024-01-01T00:00:00.000Z" },
  session: overrides.session ?? createTestSession(),
  runtime_history: {
    status: "settled",
    session_id: (overrides.session ?? createTestSession()).id,
    revision: (overrides.session ?? createTestSession()).revision,
    settlement_generation: trustedSettlementGeneration(1),
    selection: { kind: "empty" },
    messages: messages.map(messageToResponse),
    workflow_history: [],
    action_settlement: null,
  } satisfies RuntimeHistorySettledResponse,
  workflow_execution_history: overrides.workflow_execution_history ?? { entries: [], next_cursor: null },
});

export const createListResponse = (
  sessions: ChatSessionResponse[],
  overrides: Partial<ChatSessionListResponse> = {},
): ChatSessionListResponse => ({
  sessions,
  page: overrides.page ?? 0,
  limit: overrides.limit ?? 10,
  has_more: overrides.has_more ?? false,
  next_page: overrides.next_page ?? null,
  total_count: overrides.total_count ?? sessions.length,
});

export const createTestQueryClient = () =>
  new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });

export const createWrapper = (queryClient = createTestQueryClient()) => {
  return ({ children }: { children: ReactNode }) => (
    <I18nextProvider i18n={i18n}>
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>{children}</MemoryRouter>
      </QueryClientProvider>
    </I18nextProvider>
  );
};
