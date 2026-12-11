import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CLIENT_ERROR_CODE, ClientCodedError } from "@/types/errors";
import { useInfiniteChatSessionList, usePagedChatSessionList } from "./chatSessionListQueries";

const mockUseApiInfiniteQuery = vi.fn();
const mockUseApiQuery = vi.fn();

vi.mock("@/hooks/api/useApiInfiniteQuery", () => ({
  useApiInfiniteQuery: (config: unknown) => mockUseApiInfiniteQuery(config),
}));

vi.mock("@/hooks/api/useApiQuery", () => ({
  useApiQuery: (config: unknown) => mockUseApiQuery(config),
}));

vi.mock("./chatSessionService", () => ({
  chatSessionService: {
    listSessions: vi.fn(),
  },
}));

describe("chat session list failure classification", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("opts the infinite session list query into the reason-specific operation message", () => {
    mockUseApiInfiniteQuery.mockImplementation((config) => config);
    renderHook(() => useInfiniteChatSessionList());

    expect(mockUseApiInfiniteQuery).toHaveBeenCalledWith(
      expect.objectContaining({
        failurePolicy: expect.objectContaining({
          kind: "notify",
          reasonSpecificOperationMessage: "client-coded",
        }),
      }),
    );
  });

  it("opts the paged session list query into the reason-specific operation message", () => {
    mockUseApiQuery.mockImplementation((config) => config);
    renderHook(() => usePagedChatSessionList());

    expect(mockUseApiQuery).toHaveBeenCalledWith(
      expect.objectContaining({
        failurePolicy: expect.objectContaining({
          kind: "notify",
          reasonSpecificOperationMessage: "client-coded",
        }),
      }),
    );
  });

  it("rejects with the recognized empty-response client code when the infinite query fetches an empty page", async () => {
    mockUseApiInfiniteQuery.mockImplementation((config) => config);
    renderHook(() => useInfiniteChatSessionList());
    const { chatSessionService } = await import("./chatSessionService");
    vi.mocked(chatSessionService.listSessions).mockResolvedValueOnce(undefined);

    const { queryFn } = mockUseApiInfiniteQuery.mock.calls[0][0] satisfies {
      queryFn: (pageParam: number, signal: AbortSignal) => Promise<unknown>;
    };

    await expect(queryFn(0, new AbortController().signal)).rejects.toMatchObject({
      code: CLIENT_ERROR_CODE.CHAT_SESSION_LIST_EMPTY_RESPONSE,
      context: { responsePresent: false },
    });
    await expect(queryFn(0, new AbortController().signal)).rejects.toBeInstanceOf(ClientCodedError);
  });

  it("rejects with the recognized empty-response client code when the paged query fetches an empty page", async () => {
    mockUseApiQuery.mockImplementation((config) => config);
    renderHook(() => usePagedChatSessionList());
    const { chatSessionService } = await import("./chatSessionService");
    vi.mocked(chatSessionService.listSessions).mockResolvedValueOnce(undefined);

    const { queryFn } = mockUseApiQuery.mock.calls[0][0] satisfies {
      queryFn: (signal: AbortSignal) => Promise<unknown>;
    };

    await expect(queryFn(new AbortController().signal)).rejects.toMatchObject({
      code: CLIENT_ERROR_CODE.CHAT_SESSION_LIST_EMPTY_RESPONSE,
      context: { responsePresent: false },
    });
  });
});
