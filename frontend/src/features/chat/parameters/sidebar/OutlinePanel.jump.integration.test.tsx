import { act, fireEvent, render, renderHook, screen } from "@testing-library/react";
import type { RefObject } from "react";
import type { VListHandle } from "virtua";
import { afterEach, describe, expect, it, vi } from "vitest";
import { useMessageJumpTarget } from "@/features/chat/messages/hooks";
import { ChatTreeBuilder, testMessageId } from "@/features/chat/test-utils";
import type { Message } from "@/types/chat";
import { OutlinePanel } from "./OutlinePanel";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string, options?: Record<string, unknown>) => {
      if (key === "chat.parameters.outline.rowLabel") return `Jump to message #${options?.position}`;
      return key;
    },
  }),
}));

const mockVListHandle = (): Pick<VListHandle, "scrollToIndex"> => ({
  scrollToIndex: vi.fn(),
});

describe("OutlinePanel row click -> message jump target (representative integration)", () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it("scrolls to and highlights the message list row identified by the outline row that was clicked", async () => {
    const tree = new ChatTreeBuilder()
      .addRoot({ id: "m1", role: "user", text: "First" })
      .addChild("m1", { id: "a1", role: "assistant", text: "Second" })
      .addChild("a1", { id: "m2", role: "user", text: "Third" })
      .build();
    const activeMessages: Message[] = [
      tree.roots[0]!.message,
      tree.roots[0]!.children[0]!.message,
      tree.nodeMap.get(testMessageId("m2"))!.message,
    ];

    let jumpToMessageId: string | null = null;
    const setJumpToMessageId = (id: string) => {
      jumpToMessageId = id;
    };

    render(
      <OutlinePanel
        messages={activeMessages}
        chatTree={tree}
        activeMessageId={testMessageId("m2")}
        onJumpToMessage={setJumpToMessageId}
      />,
    );

    fireEvent.click(await screen.findByRole("button", { name: "Jump to message #2" }));
    expect(jumpToMessageId).toBe(testMessageId("a1"));

    // Switch to fake timers only for the requestAnimationFrame-driven retry loop below;
    // findByRole above relies on real timers to resolve.
    vi.useFakeTimers();
    vi.spyOn(globalThis, "requestAnimationFrame").mockImplementation((cb) => {
      return window.setTimeout(() => cb(0), 16);
    });
    vi.spyOn(globalThis, "cancelAnimationFrame").mockImplementation((id) => {
      clearTimeout(id);
    });

    const list = mockVListHandle();
    const onJumped = vi.fn();
    const { result } = renderHook(() => {
      const vListRef: RefObject<{ scrollToIndex: typeof list.scrollToIndex }> = { current: list };
      return useMessageJumpTarget(activeMessages, vListRef, jumpToMessageId, onJumped);
    });

    act(() => {
      vi.advanceTimersByTime(16);
    });

    expect(list.scrollToIndex).toHaveBeenCalledWith(1, { align: "center" });
    expect(result.current.highlightedMessageId).toBe(testMessageId("a1"));
  });
});
