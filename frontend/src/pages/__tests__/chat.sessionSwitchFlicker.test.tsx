import { QueryClient } from "@tanstack/react-query";
import { act, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import { buildChatHistoryResponse } from "../../features/chat/facade/useChatPageEffects.testUtils";
import { createTree, mockChatHistory, mockMessageListRender, mockUseChat, resetMocks } from "./chat.mocks";

const SESSION_A = "11111111-1111-4111-8111-111111111111";
const SESSION_B = "22222222-2222-4222-8222-222222222222";

describe("ChatPage session switch flicker", () => {
  let queryClient: QueryClient;

  const renderWithProviders = async (initialEntries: string[]) => {
    let result!: ReturnType<typeof render>;
    await act(async () => {
      result = render(createTree(queryClient, initialEntries));
    });
    return result;
  };

  beforeEach(() => {
    resetMocks();
    queryClient = new QueryClient({
      defaultOptions: {
        queries: { retry: false },
        mutations: { retry: false },
      },
    });
  });

  it("does not replace the whole page with a full-screen loading state on a cache-miss session switch", async () => {
    mockChatHistory.data = null;
    mockChatHistory.isLoading = true;
    mockChatHistory.isFetching = true;

    vi.useFakeTimers();
    try {
      await renderWithProviders([`/chat/${SESSION_A}`]);

      // The layout (composer, VList mount) must stay mounted even while history is loading.
      expect(screen.getByTestId("chat-input")).toBeInTheDocument();
      expect(screen.getByTestId("message-list")).toBeInTheDocument();
      // A scoped safety board over the message area is expected immediately (it must never show a
      // previous session's messages), instead of a full-page swap.
      expect(screen.getByRole("status")).toBeInTheDocument();
      // A genuinely slow, real network fetch reveals "Loading..." text once it has stayed in
      // flight past the flash-avoidance reveal delay.
      act(() => {
        vi.advanceTimersByTime(200);
      });
      expect(screen.getByRole("status")).toHaveTextContent("common.states.loading");
    } finally {
      vi.useRealTimers();
    }
  });

  it("does not flash the 'Loading...' text when a fetch resolves within the reveal delay", async () => {
    mockChatHistory.data = null;
    mockChatHistory.isLoading = true;
    mockChatHistory.isFetching = true;

    vi.useFakeTimers();
    try {
      await renderWithProviders([`/chat/${SESSION_A}`]);
      expect(screen.getByRole("status")).toHaveTextContent("");

      act(() => {
        vi.advanceTimersByTime(30);
      });
      expect(screen.getByRole("status")).toHaveTextContent("");
    } finally {
      vi.useRealTimers();
    }
  });

  it("never shows the 'Loading...' text on a cache hit, even though the safety board is shown", async () => {
    // A cache-hit session switch: react-query already resolved isFetching back to false, so there is
    // nothing the user is actually waiting on. Only the rAF-deferred visible-tree apply is pending.
    mockChatHistory.data = null;
    mockChatHistory.isLoading = false;
    mockChatHistory.isFetching = false;

    vi.useFakeTimers();
    try {
      await renderWithProviders([`/chat/${SESSION_A}`]);
      expect(screen.getByRole("status")).toHaveTextContent("");

      act(() => {
        vi.advanceTimersByTime(1000);
      });
      expect(screen.getByRole("status")).toHaveTextContent("");
    } finally {
      vi.useRealTimers();
    }
  });

  it("keeps the composer mounted across a session switch instead of unmounting and remounting the layout", async () => {
    mockChatHistory.data = null;
    mockChatHistory.isLoading = false;

    const { rerender } = await renderWithProviders([`/chat/${SESSION_A}`]);
    const initialComposer = screen.getByTestId("chat-input");
    expect(mockMessageListRender).toHaveBeenCalled();
    mockMessageListRender.mockClear();

    // Switching sessions: history for the new session is not in cache yet.
    mockChatHistory.isLoading = true;
    await act(async () => {
      rerender(createTree(queryClient, [`/chat/${SESSION_B}`]));
    });

    // Same DOM node for the composer means the layout was never unmounted.
    expect(screen.getByTestId("chat-input")).toBe(initialComposer);
    // MessageList (VList owner) must not have been unmounted/remounted either.
    expect(screen.getByTestId("message-list")).toBeInTheDocument();
  });

  it("does not show stale messages once a persisted session's history query resolves without a matching sync mark", async () => {
    mockChatHistory.data = null;
    mockChatHistory.isLoading = true;
    mockUseChat.messages = [];

    vi.useFakeTimers();
    try {
      await renderWithProviders([`/chat/${SESSION_A}`]);

      // Scoped indicator becomes visible while the settled history has not yet been applied to the
      // visible tree, even though isLoading has already resolved to false at the query layer in some
      // interleavings covered by presentationStatus rather than raw isLoading.
      act(() => {
        vi.advanceTimersByTime(200);
      });
      expect(screen.getByRole("status")).toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });

  it("removes the safety board after the accepted history apply updates presentation state", async () => {
    mockChatHistory.data = null;
    mockChatHistory.isLoading = false;
    mockChatHistory.isFetching = false;
    mockUseChat.messages = [{ id: "message-1", role: "user", parts: [{ type: "text", text: "Original content" }] }];

    vi.useFakeTimers();
    try {
      const { rerender } = await renderWithProviders([`/chat/${SESSION_A}`]);
      expect(screen.getByRole("status")).toBeInTheDocument();

      mockChatHistory.data = buildChatHistoryResponse({ id: buildSessionId(SESSION_A) }, []);
      await act(async () => {
        rerender(createTree(queryClient, [`/chat/${SESSION_A}`]));
      });
      await act(async () => {
        vi.runAllTimers();
        await Promise.resolve();
      });

      expect(screen.queryByRole("status")).not.toBeInTheDocument();
      expect(screen.getByTestId("messages-editable")).toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });
});
