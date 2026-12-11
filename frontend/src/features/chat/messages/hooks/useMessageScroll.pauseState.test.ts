import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createTestMessage } from "@/features/chat/test-utils";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import { useMessageScroll } from "./useMessageScroll";

type MockVList = {
  scrollToIndex: ReturnType<typeof vi.fn>;
  scrollTo: ReturnType<typeof vi.fn>;
  scrollOffset: number;
  scrollSize: number;
  viewportSize: number;
};

const mockVListHandle = (
  overrides: Partial<Pick<MockVList, "scrollOffset" | "scrollSize" | "viewportSize">> = {},
): MockVList => ({
  scrollToIndex: vi.fn(),
  scrollTo: vi.fn(),
  scrollOffset: overrides.scrollOffset ?? 600,
  scrollSize: overrides.scrollSize ?? 1_000,
  viewportSize: overrides.viewportSize ?? 400,
});

describe("useMessageScroll - offset-based pause state", () => {
  beforeEach(() => {
    vi.spyOn(globalThis, "requestAnimationFrame").mockImplementation((callback) => {
      callback(0);
      return 0;
    });
    vi.spyOn(globalThis, "cancelAnimationFrame").mockImplementation(() => {});
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  const renderWithList = (list: MockVList = mockVListHandle(), messages: Message[] = []) => {
    const rendered = renderHook(
      ({ currentMessages }: { currentMessages: Message[] }) =>
        useMessageScroll(currentMessages, false, buildMessageId("msg1")),
      { initialProps: { currentMessages: messages } },
    );
    // @ts-expect-error - Mocking VListHandle
    rendered.result.current.vListRef.current = list;
    return { ...rendered, list };
  };

  it("uses the first measured notification as the offset baseline", () => {
    const { result } = renderWithList();

    act(() => {
      result.current.handleUserScrollIntent();
      result.current.handleScroll(500);
    });

    expect(result.current.isAutoScrollPaused).toBe(false);
  });

  it("pauses only after an intent-backed upward offset change away from bottom", () => {
    const { result } = renderWithList();

    act(() => result.current.handleScroll(600));
    act(() => {
      result.current.handleUserScrollIntent();
      result.current.handleScroll(500);
    });

    expect(result.current.isAutoScrollPaused).toBe(true);
  });

  it("does not pause for a programmatic or ResizeObserver offset change without intent", () => {
    const { result } = renderWithList();

    act(() => {
      result.current.handleScroll(600);
      result.current.handleScroll(500);
    });

    expect(result.current.isAutoScrollPaused).toBe(false);
  });

  it("does not pause when the VList notification offset is unchanged", () => {
    const { result } = renderWithList();

    act(() => result.current.handleScroll(600));
    act(() => {
      result.current.handleUserScrollIntent();
      result.current.handleScroll(600);
    });

    expect(result.current.isAutoScrollPaused).toBe(false);
  });

  it("does not pause for downward movement from the top", () => {
    const { result } = renderWithList();

    act(() => result.current.handleScroll(0));
    act(() => {
      result.current.handleUserScrollIntent();
      result.current.handleScroll(100);
    });

    expect(result.current.isAutoScrollPaused).toBe(false);
  });

  it("invalidates the baseline while the VList is unmeasured or not scrollable", () => {
    const list = mockVListHandle({ viewportSize: 0 });
    const { result } = renderWithList(list);

    act(() => result.current.handleScroll(600));
    list.viewportSize = 400;
    act(() => {
      result.current.handleUserScrollIntent();
      result.current.handleScroll(500);
    });

    expect(result.current.isAutoScrollPaused).toBe(false);

    act(() => result.current.handleScroll(500));
    act(() => {
      result.current.handleUserScrollIntent();
      result.current.handleScroll(400);
    });

    expect(result.current.isAutoScrollPaused).toBe(true);
  });

  it("updates the last offset while paused without changing the owner policy", () => {
    const { result } = renderWithList();

    act(() => result.current.handleScroll(600));
    act(() => {
      result.current.handleUserScrollIntent();
      result.current.handleScroll(500);
    });
    expect(result.current.isAutoScrollPaused).toBe(true);

    act(() => {
      result.current.handleUserScrollIntent();
      result.current.handleScroll(400);
    });
    expect(result.current.isAutoScrollPaused).toBe(true);
  });

  it("retains successive user intents when scroll notifications are coalesced", () => {
    const messages = [createTestMessage({ id: "msg1", role: "user", text: "Hello" })];
    const { result, rerender, list } = renderWithList(mockVListHandle(), messages);

    act(() => result.current.handleScroll(600));
    act(() => {
      result.current.handleUserScrollIntent();
      result.current.handleUserScrollIntent();
      result.current.handleScroll(500);
      result.current.handleScroll(400);
    });
    expect(result.current.isAutoScrollPaused).toBe(true);

    rerender({ currentMessages: [...messages, createTestMessage({ id: "msg2", role: "assistant", text: "Remote" })] });

    expect(list.scrollTo).toHaveBeenCalledWith(400);
  });

  it("resumes follow without exposing or switching a second scroll owner", () => {
    const { result } = renderWithList();

    act(() => result.current.handleScroll(600));
    act(() => {
      result.current.handleUserScrollIntent();
      result.current.handleScroll(500);
    });
    act(() => result.current.resumeAutoScroll());

    expect(result.current.isAutoScrollPaused).toBe(false);
  });

  it("does not pause immediately from the user-intent callback", () => {
    const { result } = renderWithList();

    act(() => result.current.handleUserScrollIntent());

    expect(result.current.isAutoScrollPaused).toBe(false);
  });
});
