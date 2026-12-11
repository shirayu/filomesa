import { renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ChatTreeBuilder } from "@/features/chat/test-utils";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import { useBranchNavigation } from "./useBranchNavigation";

describe("useBranchNavigation - Edge cases", () => {
  it("should handle null messageId", () => {
    const tree = new ChatTreeBuilder()
      .addRoot({ id: "msg-1", role: "user", text: "Question" })
      .addChild("msg-1", { id: "msg-2", role: "assistant", text: "Answer" })
      .build();

    const { result } = renderHook(() =>
      useBranchNavigation({
        chatTree: tree,
        messageId: null,
        onSelectMessage: vi.fn(),
      }),
    );

    expect(result.current.currentIndex).toBe(-1);
    expect(result.current.siblingPosition).toBeNull();
    expect(result.current.previousSibling).toBeNull();
    expect(result.current.nextSibling).toBeNull();
  });

  it("should handle empty string messageId as null", () => {
    const tree = new ChatTreeBuilder()
      .addRoot({ id: "msg-1", role: "user", text: "Question" })
      .addChild("msg-1", { id: "msg-2", role: "assistant", text: "Answer" })
      .build();

    const { result } = renderHook(() =>
      useBranchNavigation({
        chatTree: tree,
        messageId: buildMessageId(""),
        onSelectMessage: vi.fn(),
      }),
    );

    expect(result.current.currentIndex).toBe(-1);
    expect(result.current.siblingPosition).toBeNull();
  });

  it("should handle whitespace-only messageId as null", () => {
    const tree = new ChatTreeBuilder()
      .addRoot({ id: "msg-1", role: "user", text: "Question" })
      .addChild("msg-1", { id: "msg-2", role: "assistant", text: "Answer" })
      .build();

    const { result } = renderHook(() =>
      useBranchNavigation({
        chatTree: tree,
        messageId: buildMessageId("   "),
        onSelectMessage: vi.fn(),
      }),
    );

    expect(result.current.currentIndex).toBe(-1);
    expect(result.current.siblingPosition).toBeNull();
  });

  it("should handle messages without created_at dates", () => {
    const tree = new ChatTreeBuilder()
      .addRoot({ id: "msg-1", role: "user", text: "Question" })
      .addChild("msg-1", { id: "msg-2", role: "assistant", text: "Answer 1" })
      .addChild("msg-1", { id: "msg-3", role: "assistant", text: "Answer 2" })
      .build();

    // Remove created_at from messages
    tree.roots[0].children[0]!.message.created_at = null;
    tree.roots[0].children[1]!.message.created_at = null;

    const { result } = renderHook(() =>
      useBranchNavigation({
        chatTree: tree,
        messageId: tree.roots[0]!.children[0]?.message.id,
        onSelectMessage: vi.fn(),
      }),
    );

    // Should still work, sorting by 0 for both
    expect(result.current.hasSiblings).toBe(true);
    expect(result.current.sortedSiblings).toHaveLength(2);
  });

  it("should memoize results to avoid unnecessary recalculations", () => {
    const tree = new ChatTreeBuilder()
      .addRoot({ id: "msg-1", role: "user", text: "Question" })
      .addChild("msg-1", { id: "msg-2", role: "assistant", text: "Answer 1" })
      .addChild("msg-1", { id: "msg-3", role: "assistant", text: "Answer 2" })
      .build();

    const { result, rerender } = renderHook(() =>
      useBranchNavigation({
        chatTree: tree,
        messageId: tree.roots[0]!.children[0]?.message.id,
        onSelectMessage: vi.fn(),
      }),
    );

    const firstRender = result.current;
    rerender();
    const secondRender = result.current;

    // Should return same object references (memoized)
    expect(firstRender.sortedSiblings).toBe(secondRender.sortedSiblings);
    expect(firstRender.previousSibling).toBe(secondRender.previousSibling);
    expect(firstRender.nextSibling).toBe(secondRender.nextSibling);
  });
});
