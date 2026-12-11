import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import type { CrossSessionSearchChatMessageResult } from "@/types/api/types.gen";

const mockHandleError = vi.fn();
const mockSearchMessages = vi.fn();
const mockSearchMessagesPort = (...args: unknown[]) => mockSearchMessages(...args);

vi.mock("@/hooks/useDebounce", () => ({
  useDebounce: <T,>(value: T) => value,
}));

vi.mock("./globalChatSearchPort", () => ({
  useGlobalChatSearchPort: () => ({ searchMessages: mockSearchMessagesPort }),
}));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({ handleError: mockHandleError }),
}));

vi.mock("react-i18next", async (importOriginal) => {
  const actual = await importOriginal<typeof import("react-i18next")>();
  return {
    ...actual,
    useTranslation: () => ({ t: (key: string) => key }),
  };
});

import { useGlobalChatSearch } from "./useGlobalChatSearch";

const makeResult = (
  id: string,
  sessionId: string,
  createdAt = "2025-01-01T00:00:00.000Z",
): CrossSessionSearchChatMessageResult => ({
  message: {
    id: buildMessageId(id),
    role: "user",
    parts: [{ type: "text", text: `hello ${id}` }],
    session_id: buildSessionId(sessionId),
    user_id: buildUserId("user1"),
    parent_chat_message_id: null,
    created_at: createdAt,
  },
  snippet: `hello ${id}`,
  session_id: buildSessionId(sessionId),
  session_title: `Session ${sessionId}`,
});

describe("useGlobalChatSearch", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("does not call the API for an empty query", async () => {
    const searchSpy = mockSearchMessages;

    const { result } = renderHook(() => useGlobalChatSearch(""));

    expect(result.current.results).toEqual([]);
    expect(result.current.totalCount).toBe(0);
    await Promise.resolve();
    expect(searchSpy).not.toHaveBeenCalled();
  });

  it("calls searchAllChatMessages once with trimmed terms", async () => {
    const searchSpy = mockSearchMessages.mockResolvedValue({ results: [], total_count: 0, offset: 0, limit: 20 });

    const { result } = renderHook(() => useGlobalChatSearch("  hello world  "));

    await waitFor(() => expect(searchSpy).toHaveBeenCalled());
    await waitFor(() => expect(result.current.isSearching).toBe(false));

    expect(searchSpy).toHaveBeenCalledTimes(1);
    expect(searchSpy).toHaveBeenCalledWith(["hello", "world"], 0, 20);
  });

  it("keeps only the last request's results under rapid query changes (race guard)", async () => {
    let resolveFirst:
      | ((value: {
          results: CrossSessionSearchChatMessageResult[];
          total_count: number;
          offset: number;
          limit: number;
        }) => void)
      | undefined;
    const firstPromise = new Promise<{
      results: CrossSessionSearchChatMessageResult[];
      total_count: number;
      offset: number;
      limit: number;
    }>((resolve) => {
      resolveFirst = resolve;
    });

    const searchSpy = mockSearchMessages
      .mockImplementationOnce(() => firstPromise)
      .mockImplementationOnce(() =>
        Promise.resolve({ results: [makeResult("second", "session-2")], total_count: 1, offset: 0, limit: 20 }),
      );

    const { result, rerender } = renderHook(({ query }) => useGlobalChatSearch(query), {
      initialProps: { query: "first" },
    });

    await waitFor(() => expect(searchSpy).toHaveBeenCalledTimes(1));

    rerender({ query: "second" });

    await waitFor(() => expect(searchSpy).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(result.current.results).toHaveLength(1));
    expect(result.current.results[0].session_id).toBe(buildSessionId("session-2"));

    // The stale first request resolving afterwards must not clobber the newer result.
    resolveFirst?.({ results: [makeResult("first", "session-1")], total_count: 1, offset: 0, limit: 20 });
    await act(async () => {
      await Promise.resolve();
    });
    expect(result.current.results).toHaveLength(1);
    expect(result.current.results[0].session_id).toBe(buildSessionId("session-2"));
  });

  it("calls handleError on failure and clears results for the first page", async () => {
    mockSearchMessages.mockRejectedValue(new Error("boom"));

    const { result } = renderHook(() => useGlobalChatSearch("failing query"));

    await waitFor(() => expect(mockHandleError).toHaveBeenCalledWith(expect.any(Error), "error.chat.searchFailed"));
    await waitFor(() => expect(result.current.isSearching).toBe(false));
    expect(result.current.results).toEqual([]);
    expect(result.current.totalCount).toBe(0);
  });

  it("load more increments the offset by 20 and appends results", async () => {
    const searchSpy = mockSearchMessages
      .mockResolvedValueOnce({
        results: [makeResult("a", "session-1")],
        total_count: 2,
        offset: 0,
        limit: 20,
      })
      .mockResolvedValueOnce({
        results: [makeResult("b", "session-1")],
        total_count: 2,
        offset: 20,
        limit: 20,
      });

    const { result } = renderHook(() => useGlobalChatSearch("query"));

    await waitFor(() => expect(result.current.results).toHaveLength(1));
    expect(result.current.hasMore).toBe(true);

    act(() => {
      result.current.loadMore();
    });

    await waitFor(() => expect(searchSpy).toHaveBeenLastCalledWith(["query"], 20, 20));
    await waitFor(() => expect(result.current.results).toHaveLength(2));
    expect(result.current.results.map((r) => r.message.id)).toEqual([buildMessageId("a"), buildMessageId("b")]);
    expect(result.current.resultListResetVersion).toBe(0);
  });

  it("resets the result list instance when the query changes without resetting it for load more", async () => {
    const searchSpy = mockSearchMessages.mockResolvedValue({
      results: [makeResult("result", "session-1")],
      total_count: 1,
      offset: 0,
      limit: 20,
    });

    const { result, rerender } = renderHook(({ query }) => useGlobalChatSearch(query), {
      initialProps: { query: "first" },
    });

    await waitFor(() => expect(searchSpy).toHaveBeenCalledTimes(1));
    expect(result.current.resultListResetVersion).toBe(0);

    rerender({ query: "second" });

    await waitFor(() => expect(searchSpy).toHaveBeenCalledTimes(2));
    expect(result.current.resultListResetVersion).toBe(1);
  });

  it("renders a highlighted snippet around the matched term", async () => {
    mockSearchMessages.mockResolvedValue({
      results: [],
      total_count: 0,
      offset: 0,
      limit: 20,
    });

    const { result } = renderHook(() => useGlobalChatSearch("hello"));
    await waitFor(() => expect(mockSearchMessages).toHaveBeenCalled());

    const snippet = result.current.renderSnippet("say hello world");
    expect(snippet).toBeTruthy();
  });
});
