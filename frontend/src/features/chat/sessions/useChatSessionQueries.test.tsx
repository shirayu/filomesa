import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { authRecoveryService } from "@/hooks/auth/authRecoveryService";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import { trustedSessionRevision } from "@/types/semantic-types.gen";
import { getExpectedSessionRevision, resetChatSaveCoordinatorForTest } from "./chatSaveCoordinator";
import { chatSessionQueryKeys } from "./chatSessionQueryCache";
import { chatSessionService } from "./chatSessionService";
import { useChatHistory } from "./useChatHistory";
import { useChatSessionMeta } from "./useChatSessionMeta";
import {
  useChatSessions,
  useDeleteChatSession,
  usePagedChatSessionList,
  useUpdateChatSessionTitle,
} from "./useChatSessionQueries";
import {
  createHistoryResponse,
  createListResponse,
  createTestMessage,
  createTestQueryClient,
  createTestSession,
  createWrapper,
} from "./useChatSessionQueries.test-helpers";

// Mock services
vi.mock("./chatSessionService", () => ({
  chatSessionService: {
    listSessions: vi.fn(),
    deleteSession: vi.fn(),
    updateTitle: vi.fn(),
    getChatHistory: vi.fn(),
    getChatSessionMetadata: vi.fn(),
  },
}));

vi.mock("@/hooks/useUserSetting", () => ({
  useUserSetting: vi.fn(() => ({
    setting: {
      auto_title_generation_prompt: "Generate a concise title",
      auto_multiple_title_generation_prompt: "Generate 3 title suggestions",
      auto_multiple_title_generation_max_tokens: 2000,
      title_generation_context_max_chars: 3000,
    },
  })),
}));

vi.mock("@/hooks/auth/authRecoveryService", () => ({
  authRecoveryService: {
    canRecover: vi.fn(() => true),
    recover: vi.fn(),
    setRecoveryEnabled: vi.fn(),
    getAuthSessionGenerationSnapshot: vi.fn(() => 0),
  },
}));

describe("useChatSessions", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    resetChatSaveCoordinatorForTest();
    vi.mocked(authRecoveryService.recover).mockResolvedValue({ status: "recovered" });
  });

  it("should fetch chat sessions", async () => {
    const mockSessions = [
      createTestSession({
        id: buildSessionId("session-1"),
        title: "Session 1",
        created_at: "2024-01-01T00:00:00Z",
      }),
      createTestSession({ id: "session-2", title: "Session 2", created_at: "2024-01-02T00:00:00Z" }),
    ];
    const mockResponse = createListResponse(mockSessions, { limit: 5 });

    vi.mocked(chatSessionService.listSessions).mockResolvedValueOnce(mockResponse);

    const { result } = renderHook(() => useChatSessions({ limit: 5 }), { wrapper: createWrapper() });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });

    expect(result.current.sessions).toEqual(mockSessions);
    expect(chatSessionService.listSessions).toHaveBeenCalledWith({
      page: 0,
      limit: 5,
      signal: expect.any(AbortSignal),
    });
  });

  it("does not seed coordinator revisions from session list rows", async () => {
    vi.mocked(chatSessionService.listSessions).mockResolvedValueOnce(
      createListResponse([createTestSession({ id: buildSessionId("session-1"), revision: trustedSessionRevision(9) })]),
    );

    const { result } = renderHook(() => useChatSessions(), { wrapper: createWrapper() });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });

    expect(() => getExpectedSessionRevision(buildSessionId("session-1"))).toThrow();
  });

  it("should fetch next page when requested", async () => {
    const pageOneSessions = [
      createTestSession({ id: buildSessionId("session-1") }),
      createTestSession({ id: "session-2" }),
    ];
    const pageTwoSessions = [createTestSession({ id: "session-3" }), createTestSession({ id: "session-4" })];
    vi.mocked(chatSessionService.listSessions)
      .mockResolvedValueOnce(createListResponse(pageOneSessions, { limit: 2, has_more: true, next_page: 1 }))
      .mockResolvedValueOnce(createListResponse(pageTwoSessions, { page: 1, limit: 2, has_more: false }));

    const { result } = renderHook(() => useChatSessions({ limit: 2 }), { wrapper: createWrapper() });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });

    await act(async () => {
      await result.current.fetchNextPage();
    });

    await waitFor(() => {
      expect(result.current.sessions).toHaveLength(4);
    });

    expect(chatSessionService.listSessions).toHaveBeenCalledWith({
      page: 0,
      limit: 2,
      signal: expect.any(AbortSignal),
    });
    expect(chatSessionService.listSessions).toHaveBeenCalledWith({
      page: 1,
      limit: 2,
      signal: expect.any(AbortSignal),
    });
  });

  it("should throw error when data is null", async () => {
    vi.mocked(chatSessionService.listSessions).mockResolvedValueOnce(undefined);

    const { result } = renderHook(() => useChatSessions(), { wrapper: createWrapper() });

    await waitFor(
      () => {
        expect(result.current.isError).toBe(true);
      },
      { timeout: 2500 },
    );

    expect(result.current.error).toBeInstanceOf(Error);
  });

  it("should handle fetch errors", async () => {
    const error = new Error("Failed to fetch");
    vi.mocked(chatSessionService.listSessions).mockRejectedValue(error);

    const { result } = renderHook(() => useChatSessions(), { wrapper: createWrapper() });

    await waitFor(
      () => {
        expect(result.current.isError).toBe(true);
      },
      { timeout: 2500 },
    );

    expect(result.current.error).toBe(error);
  });

  it("recovers auth errors before refetching chat sessions", async () => {
    const mockSessions = [createTestSession({ id: buildSessionId("session-1") })];
    const mockResponse = createListResponse(mockSessions, { limit: 10 });

    vi.mocked(chatSessionService.listSessions)
      .mockRejectedValueOnce({ status: 401 })
      .mockResolvedValueOnce(mockResponse);

    const { result } = renderHook(() => useChatSessions(), { wrapper: createWrapper() });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });

    expect(authRecoveryService.recover).toHaveBeenCalledOnce();
    expect(chatSessionService.listSessions).toHaveBeenCalledTimes(2);
    expect(result.current.sessions).toEqual(mockSessions);
  });

  it("does not refetch chat sessions when auth recovery requires login", async () => {
    vi.mocked(authRecoveryService.recover).mockResolvedValue({ status: "auth-required" });
    vi.mocked(chatSessionService.listSessions).mockRejectedValue({ status: 401 });

    const { result } = renderHook(() => useChatSessions(), { wrapper: createWrapper() });

    await waitFor(() => {
      expect(result.current.isError).toBe(true);
    });

    expect(authRecoveryService.recover).toHaveBeenCalledOnce();
    expect(chatSessionService.listSessions).toHaveBeenCalledTimes(1);
  });
});

describe("usePagedChatSessionList", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("fetches only the requested page and exposes its response rows", async () => {
    const pageOneSessions = [createTestSession({ id: buildSessionId("session-page-one") })];
    vi.mocked(chatSessionService.listSessions).mockResolvedValueOnce(
      createListResponse(pageOneSessions, { page: 1, limit: 1, has_more: true, next_page: 2, total_count: 3 }),
    );

    const { result } = renderHook(
      () => usePagedChatSessionList({ page: 1, limit: 1, titleQuery: "project", sort: "title_asc" }),
      { wrapper: createWrapper() },
    );

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });

    expect(chatSessionService.listSessions).toHaveBeenCalledWith({
      page: 1,
      limit: 1,
      title_query: "project",
      sort: "title_asc",
      signal: expect.any(AbortSignal),
    });
    expect(result.current.data).toEqual(
      createListResponse(pageOneSessions, { page: 1, limit: 1, has_more: true, next_page: 2, total_count: 3 }),
    );
    expect(result.current.sessions).toEqual(pageOneSessions);
    expect(result.current.hasMore).toBe(true);
    expect(result.current.totalCount).toBe(3);
  });
});

describe("useDeleteChatSession", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("should delete a chat session", async () => {
    const mockResponse = { success: true };
    vi.mocked(chatSessionService.deleteSession).mockResolvedValueOnce(mockResponse);

    const { result } = renderHook(() => useDeleteChatSession(), { wrapper: createWrapper() });

    result.current.mutate(buildSessionId("session-1"));

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });

    expect(chatSessionService.deleteSession).toHaveBeenCalledWith(buildSessionId("session-1"));
  });

  it("should handle delete errors", async () => {
    const error = new Error("Failed to delete");
    vi.mocked(chatSessionService.deleteSession).mockRejectedValueOnce(error);

    const { result } = renderHook(() => useDeleteChatSession(), { wrapper: createWrapper() });

    result.current.mutate(buildSessionId("session-1"));

    await waitFor(() => {
      expect(result.current.isError).toBe(true);
    });

    expect(result.current.error).toBe(error);
  });

  it("refetches session-scoped reads after deletion fails", async () => {
    const sessionId = buildSessionId("session-1");
    const queryClient = createTestQueryClient();
    const invalidateQueries = vi.spyOn(queryClient, "invalidateQueries");
    vi.mocked(chatSessionService.deleteSession).mockRejectedValueOnce(new Error("Failed to delete"));

    const { result } = renderHook(() => useDeleteChatSession(), { wrapper: createWrapper(queryClient) });

    act(() => result.current.mutate(sessionId));

    await waitFor(() => {
      expect(result.current.isError).toBe(true);
    });

    expect(invalidateQueries).toHaveBeenCalledWith({ queryKey: CACHE_KEYS.CHAT_HISTORY(sessionId) });
    expect(invalidateQueries).toHaveBeenCalledWith({
      queryKey: CACHE_KEYS.WORKFLOW_EXECUTION_HISTORY_BASE(sessionId),
    });
    expect(invalidateQueries).toHaveBeenCalledWith({ queryKey: CACHE_KEYS.CHAT_SESSION_META(sessionId) });
  });

  it("cancels active reads before a deleted session can return not found", async () => {
    const sessionId = buildSessionId("session-1");
    const queryClient = createTestQueryClient();
    let rejectHistory!: (reason?: unknown) => void;
    let rejectMetadata!: (reason?: unknown) => void;
    let historySignal: AbortSignal | undefined;
    let metadataSignal: AbortSignal | undefined;
    const historyPromise = new Promise<never>((_resolve, reject) => {
      rejectHistory = reject;
    });
    const metadataPromise = new Promise<never>((_resolve, reject) => {
      rejectMetadata = reject;
    });
    const deletePromise = new Promise<{ success: boolean }>(() => undefined);
    const sessionNotFound = { status: 404, error_code: "error.chat.sessionNotFound" };

    vi.mocked(chatSessionService.getChatHistory).mockImplementation((_sessionId, options) => {
      historySignal = options?.signal;
      return historyPromise;
    });
    vi.mocked(chatSessionService.getChatSessionMetadata).mockImplementation((_sessionId, signal) => {
      metadataSignal = signal;
      return metadataPromise;
    });
    vi.mocked(chatSessionService.deleteSession).mockReturnValue(deletePromise);

    const { result } = renderHook(
      () => ({
        history: useChatHistory(sessionId),
        metadata: useChatSessionMeta(sessionId),
        deletion: useDeleteChatSession(),
      }),
      { wrapper: createWrapper(queryClient) },
    );

    await waitFor(() => {
      expect(chatSessionService.getChatHistory).toHaveBeenCalledWith(
        sessionId,
        expect.objectContaining({ signal: expect.any(AbortSignal) }),
      );
      expect(chatSessionService.getChatSessionMetadata).toHaveBeenCalledWith(sessionId, expect.any(AbortSignal));
    });

    act(() => result.current.deletion.mutate(sessionId));

    await waitFor(() => {
      expect(chatSessionService.deleteSession).toHaveBeenCalledWith(sessionId);
      expect(historySignal?.aborted).toBe(true);
      expect(metadataSignal?.aborted).toBe(true);
    });

    rejectHistory(sessionNotFound);
    rejectMetadata(sessionNotFound);

    await waitFor(() => {
      expect(queryClient.getQueryState(CACHE_KEYS.CHAT_HISTORY(sessionId))?.status).not.toBe("error");
      expect(queryClient.getQueryState(CACHE_KEYS.CHAT_SESSION_META(sessionId))?.status).not.toBe("error");
    });
  });

  it("keeps session metadata out of the list optimistic update", async () => {
    const queryClient = createTestQueryClient();
    const session = createTestSession({ id: buildSessionId("session-1") });
    const listQueryKey = chatSessionQueryKeys.infinite({ limit: 10 });
    queryClient.setQueryData(listQueryKey, {
      pages: [createListResponse([session], { total_count: 1 })],
      pageParams: [0],
    });
    queryClient.setQueryData(CACHE_KEYS.CHAT_SESSION_META(session.id), session);
    vi.mocked(chatSessionService.deleteSession).mockResolvedValueOnce({ success: true });
    const invalidateQueries = vi.spyOn(queryClient, "invalidateQueries");

    const { result } = renderHook(() => useDeleteChatSession(), { wrapper: createWrapper(queryClient) });

    act(() => result.current.mutate(session.id));

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });

    expect(queryClient.getQueryData(listQueryKey)).toMatchObject({
      pages: [{ sessions: [], has_more: false, next_page: null, total_count: 0 }],
    });
    expect(queryClient.getQueryData(CACHE_KEYS.CHAT_SESSION_META(session.id))).toEqual(session);
    expect(invalidateQueries).toHaveBeenCalledWith({ queryKey: CACHE_KEYS.CHAT_SESSIONS });
  });
});

describe("useChatHistory", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("keeps a newer cached history when an older in-flight response arrives", async () => {
    const sessionId = buildSessionId("session-1");
    const queryClient = createTestQueryClient();
    const newerHistory = createHistoryResponse([createTestMessage({ text: "msg2" })], {
      session: createTestSession({ id: sessionId, revision: trustedSessionRevision(2) }),
    });
    const olderHistory = createHistoryResponse([createTestMessage({ text: "msg1" })], {
      session: createTestSession({ id: sessionId, revision: trustedSessionRevision(1) }),
    });
    queryClient.setQueryData(CACHE_KEYS.CHAT_HISTORY(sessionId), newerHistory);
    vi.mocked(chatSessionService.getChatHistory).mockResolvedValueOnce(olderHistory);

    const { result } = renderHook(() => useChatHistory(sessionId), { wrapper: createWrapper(queryClient) });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });

    expect(result.current.data).toEqual(newerHistory);
    expect(result.current.data?.runtime_history.messages).toHaveLength(1);
    expect(result.current.data?.runtime_history.messages[0]?.parts).toEqual([{ type: "text", text: "msg2" }]);
  });
});

describe("useUpdateChatSessionTitle", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("should update chat session title", async () => {
    const mockResponse = {
      session: createTestSession({ id: buildSessionId("session-1"), title: "New Title" }),
    };
    vi.mocked(chatSessionService.updateTitle).mockResolvedValueOnce(mockResponse);

    const { result } = renderHook(() => useUpdateChatSessionTitle(), { wrapper: createWrapper() });

    result.current.mutate({ sessionId: buildSessionId("session-1"), title: "New Title" });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });

    expect(chatSessionService.updateTitle).toHaveBeenCalledWith(buildSessionId("session-1"), "New Title");
  });

  it("should handle update errors", async () => {
    const error = new Error("Failed to update");
    vi.mocked(chatSessionService.updateTitle).mockRejectedValueOnce(error);

    const { result } = renderHook(() => useUpdateChatSessionTitle(), { wrapper: createWrapper() });

    result.current.mutate({ sessionId: buildSessionId("session-1"), title: "New Title" });

    await waitFor(() => {
      expect(result.current.isError).toBe(true);
    });

    expect(result.current.error).toBe(error);
  });

  it("updates session metadata after the title mutation settles", async () => {
    const queryClient = createTestQueryClient();
    const session = createTestSession({ id: buildSessionId("session-1") });
    const listQueryKey = chatSessionQueryKeys.infinite({ limit: 10 });
    queryClient.setQueryData(listQueryKey, {
      pages: [createListResponse([session])],
      pageParams: [0],
    });
    queryClient.setQueryData(CACHE_KEYS.CHAT_SESSION_META(session.id), session);
    vi.mocked(chatSessionService.updateTitle).mockResolvedValueOnce({
      session: { ...session, title: "New Title" },
    });

    const { result } = renderHook(() => useUpdateChatSessionTitle(), { wrapper: createWrapper(queryClient) });

    act(() => result.current.mutate({ sessionId: session.id, title: "New Title" }));

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });

    expect(queryClient.getQueryData(listQueryKey)).toMatchObject({
      pages: [{ sessions: [{ id: session.id, title: "New Title" }] }],
    });
    expect(queryClient.getQueryData(CACHE_KEYS.CHAT_SESSION_META(session.id))).toMatchObject({ title: "New Title" });
  });
});
