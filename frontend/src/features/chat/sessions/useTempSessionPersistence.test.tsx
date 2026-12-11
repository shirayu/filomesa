import { type InfiniteData, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { I18nextProvider } from "react-i18next";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "@/lib/i18n";
import {
  buildMediaAssetId,
  buildMessageId,
  buildPartId,
  buildSessionId,
  buildUserId,
} from "@/test/utils/semantic-type-builders";
import type { ChatSessionListResponse, ChatSessionResponse, ImagePart } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import { trustedSessionRevision } from "@/types/semantic-types.gen";
import { chatSessionQueryKeys } from "./chatSessionQueryCache";
import { chatSessionService } from "./chatSessionService";
import { useChatSessions } from "./useChatSessionQueries";
import { useTempSessionPersistence } from "./useTempSessionPersistence";

vi.mock("./chatSessionService", () => ({
  chatSessionService: {
    listSessions: vi.fn(),
    saveSession: vi.fn(),
  },
}));

const mockNavigate = vi.fn();

vi.mock("react-router", async () => {
  const actual = await vi.importActual<typeof import("react-router")>("react-router");
  return {
    ...actual,
    useNavigate: () => mockNavigate,
  };
});

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
  },
}));

const createSession = (overrides: Partial<ChatSessionResponse> = {}): ChatSessionResponse => ({
  id: overrides.id ?? buildSessionId("session-1"),
  user_id: overrides.user_id ?? buildUserId("user-1"),
  title: overrides.title ?? "Session 1",
  created_at: overrides.created_at ?? "2026-03-03T00:00:00Z",
  last_activity: overrides.last_activity ?? "2026-03-03T00:00:00Z",
  revision: trustedSessionRevision(1),
});

const createListResponse = (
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

const createMessage = (overrides: Partial<Message> & { text?: string } = {}): Message => {
  const { text, ...rest } = overrides;
  const resolvedText = text ?? "hello";
  return {
    id: rest.id ?? buildMessageId("message-1"),
    role: rest.role ?? "user",
    parts: [{ type: "text", text: resolvedText }],
    session_id: rest.session_id ?? null,
    user_id: rest.user_id ?? buildUserId("user-1"),
    parent_chat_message_id: rest.parent_chat_message_id ?? null,
    created_at: rest.created_at ?? "2026-03-03T00:00:00Z",
    generation_request: rest.generation_request ?? undefined,
    generation_result: rest.generation_result ?? undefined,
    generation_telemetry: rest.generation_telemetry ?? undefined,
    isStreaming: rest.isStreaming ?? false,
  };
};

const createWrapper = (queryClient: QueryClient) => {
  return ({ children }: { children: ReactNode }) => (
    <I18nextProvider i18n={i18n}>
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>{children}</MemoryRouter>
      </QueryClientProvider>
    </I18nextProvider>
  );
};

describe("useTempSessionPersistence", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("updates chat session cache immediately after saving a temp chat", async () => {
    const queryClient = new QueryClient({
      defaultOptions: {
        queries: { retry: false },
        mutations: { retry: false },
      },
    });
    const existingSession = createSession({ id: buildSessionId("session-existing"), title: "Existing Session" });
    const savedSession = createSession({
      id: buildSessionId("session-saved"),
      title: "Saved Temp Session",
      created_at: "2026-03-03T01:00:00Z",
      last_activity: "2026-03-03T01:00:00Z",
      revision: trustedSessionRevision(1),
    });

    queryClient.setQueryData<InfiniteData<ChatSessionListResponse>>(chatSessionQueryKeys.infinite({ limit: 10 }), {
      pageParams: [0],
      pages: [createListResponse([existingSession], { limit: 10 })],
    });

    vi.mocked(chatSessionService.saveSession).mockResolvedValue({
      session: savedSession,
      saved_message_count: 1,
      saved_messages: [],
    });
    vi.mocked(chatSessionService.listSessions).mockResolvedValue(createListResponse([existingSession], { limit: 10 }));

    const wrapper = createWrapper(queryClient);
    const { result: sessionsResult } = renderHook(() => useChatSessions({ limit: 10 }), { wrapper });
    const { result: persistenceResult } = renderHook(
      () =>
        useTempSessionPersistence({
          isTempMode: true,
          messages: [createMessage()],
          tempTitle: savedSession.title,
        }),
      { wrapper },
    );

    await waitFor(() => {
      expect(sessionsResult.current.sessions).toEqual([existingSession]);
    });

    await act(async () => {
      await persistenceResult.current.saveTempChat();
    });

    await waitFor(() => {
      expect(sessionsResult.current.sessions.map((session) => session.id)).toEqual([
        buildSessionId("session-saved"),
        buildSessionId("session-existing"),
      ]);
    });

    expect(mockNavigate).toHaveBeenCalledWith(`/chat/${buildSessionId("session-saved")}`, { replace: false });
  });

  it("only prepends a saved temp session to the first logical page", async () => {
    const queryClient = new QueryClient({
      defaultOptions: {
        queries: { retry: false },
        mutations: { retry: false },
      },
    });
    const infiniteSession = createSession({ id: buildSessionId("session-infinite") });
    const pagedFirstSession = createSession({ id: buildSessionId("session-paged-first") });
    const pagedSecondSession = createSession({ id: buildSessionId("session-paged-second") });
    const savedSession = createSession({ id: buildSessionId("session-saved-paged"), title: "Saved Temp Session" });
    const pagedSecondResponse = createListResponse([pagedSecondSession], { page: 1, limit: 10 });

    queryClient.setQueryData<InfiniteData<ChatSessionListResponse>>(chatSessionQueryKeys.infinite({ limit: 10 }), {
      pageParams: [0],
      pages: [createListResponse([infiniteSession], { limit: 10 })],
    });
    queryClient.setQueryData(
      chatSessionQueryKeys.paged({ page: 0, limit: 10 }),
      createListResponse([pagedFirstSession], { page: 0, limit: 10 }),
    );
    queryClient.setQueryData(chatSessionQueryKeys.paged({ page: 1, limit: 10 }), pagedSecondResponse);

    vi.mocked(chatSessionService.saveSession).mockResolvedValue({
      session: savedSession,
      saved_message_count: 1,
      saved_messages: [],
    });

    const wrapper = createWrapper(queryClient);
    const { result } = renderHook(
      () =>
        useTempSessionPersistence({
          isTempMode: true,
          messages: [createMessage()],
          tempTitle: savedSession.title,
        }),
      { wrapper },
    );

    await act(async () => {
      await result.current.saveTempChat();
    });

    expect(queryClient.getQueryData(chatSessionQueryKeys.infinite({ limit: 10 }))).toMatchObject({
      pages: [{ sessions: [{ id: savedSession.id }, { id: infiniteSession.id }] }],
    });
    expect(queryClient.getQueryData(chatSessionQueryKeys.paged({ page: 0, limit: 10 }))).toMatchObject({
      sessions: [{ id: savedSession.id }, { id: pagedFirstSession.id }],
    });
    expect(queryClient.getQueryData(chatSessionQueryKeys.paged({ page: 1, limit: 10 }))).toEqual(pagedSecondResponse);
  });

  it("saves all sibling branches and preserves duplicate pending image keys", async () => {
    const queryClient = new QueryClient({
      defaultOptions: {
        queries: { retry: false },
        mutations: { retry: false },
      },
    });
    const pendingKey = "media/user-1/pending/vision/upload-1/original.jpg";
    const imagePart: ImagePart = {
      id: buildPartId("part-1"),
      type: "image" as const,
      media_type: "image/jpeg",
      media_asset_id: buildMediaAssetId(pendingKey),
    };
    const original = {
      ...createMessage({
        id: buildMessageId("message-original"),
        text: "original",
      }),
      parts: [{ type: "text", text: "original" }, imagePart],
    } satisfies Message;
    const edited = {
      ...createMessage({
        id: buildMessageId("message-edited"),
        text: "edited",
      }),
      parts: [{ type: "text", text: "edited" }, imagePart],
      parent_chat_message_id: original.parent_chat_message_id,
    } satisfies Message;
    const messages = [original, edited];
    const savedSession = createSession({ id: buildSessionId("session-saved") });
    vi.mocked(chatSessionService.saveSession).mockResolvedValue({
      session: savedSession,
      saved_message_count: messages.length,
      saved_messages: messages,
    });

    const { result } = renderHook(
      () =>
        useTempSessionPersistence({
          isTempMode: true,
          messages,
          tempTitle: "Branched chat",
        }),
      { wrapper: createWrapper(queryClient) },
    );

    await act(async () => {
      await result.current.saveTempChat();
    });

    expect(chatSessionService.saveSession).toHaveBeenCalledWith(messages, undefined, "Branched chat");
    const savedMessages = vi.mocked(chatSessionService.saveSession).mock.calls[0]?.[0] ?? [];
    const savedPendingKeys = savedMessages.flatMap((message) =>
      message.parts.flatMap((part) => (part.type === "image" ? [part.media_asset_id] : [])),
    );
    expect(savedPendingKeys).toEqual([buildMediaAssetId(pendingKey), buildMediaAssetId(pendingKey)]);
  });
});
