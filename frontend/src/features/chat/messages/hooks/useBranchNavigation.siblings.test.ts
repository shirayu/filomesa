import { renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { ChatTreeBuilder } from "@/features/chat/test-utils";
import { useBranchNavigation } from "./useBranchNavigation";

describe("useBranchNavigation - Siblings", () => {
  describe("Single branch (no siblings)", () => {
    it("should return no siblings for a linear conversation", () => {
      const tree = new ChatTreeBuilder()
        .addRoot({ id: "msg-1", role: "user", text: "Hello" })
        .addChild("msg-1", { id: "msg-2", role: "assistant", text: "Hi there" })
        .build();

      const { result } = renderHook(() =>
        useBranchNavigation({
          chatTree: tree,
          messageId: tree.roots[0]!.message.id,
          onSelectMessage: vi.fn(),
        }),
      );

      expect(result.current.hasSiblings).toBe(false);
      expect(result.current.sortedSiblings).toHaveLength(1);
      expect(result.current.currentIndex).toBe(0);
      expect(result.current.siblingPosition).toEqual({ current: 1, total: 1 });
      expect(result.current.previousSibling).toBeNull();
      expect(result.current.nextSibling).toBeNull();
    });
  });

  describe("Multiple branches", () => {
    it("should find and sort siblings by creation date", () => {
      const tree = new ChatTreeBuilder()
        .addRoot({ id: "msg-1", role: "user", text: "Question" })
        .addChild("msg-1", {
          id: "msg-2",
          role: "assistant",
          text: "Answer 1",
          created_at: "2024-01-01T10:00:00Z",
        })
        .addChild("msg-1", {
          id: "msg-3",
          role: "assistant",
          text: "Answer 2",
          created_at: "2024-01-01T10:01:00Z",
        })
        .addChild("msg-1", {
          id: "msg-4",
          role: "assistant",
          text: "Answer 3",
          created_at: "2024-01-01T10:02:00Z",
        })
        .build();

      const middleMessageId = tree.roots[0]!.children[1]?.message.id;

      const { result } = renderHook(() =>
        useBranchNavigation({
          chatTree: tree,
          messageId: middleMessageId,
          onSelectMessage: vi.fn(),
        }),
      );

      expect(result.current.hasSiblings).toBe(true);
      expect(result.current.sortedSiblings).toHaveLength(3);
      expect(result.current.currentIndex).toBe(1);
      expect(result.current.siblingPosition).toEqual({ current: 2, total: 3 });
      expect(result.current.previousSibling).toBeTruthy();
      expect(result.current.nextSibling).toBeTruthy();
      expect(extractDisplayText(result.current.previousSibling!.message)).toBe("Answer 1");
      expect(extractDisplayText(result.current.nextSibling!.message)).toBe("Answer 3");
    });

    it("should handle first sibling with no previous", () => {
      const tree = new ChatTreeBuilder()
        .addRoot({ id: "msg-1", role: "user", text: "Question" })
        .addChild("msg-1", {
          id: "msg-2",
          role: "assistant",
          text: "Answer 1",
          created_at: "2024-01-01T10:00:00Z",
        })
        .addChild("msg-1", {
          id: "msg-3",
          role: "assistant",
          text: "Answer 2",
          created_at: "2024-01-01T10:01:00Z",
        })
        .build();

      const firstMessageId = tree.roots[0]!.children[0]?.message.id;

      const { result } = renderHook(() =>
        useBranchNavigation({
          chatTree: tree,
          messageId: firstMessageId,
          onSelectMessage: vi.fn(),
        }),
      );

      expect(result.current.currentIndex).toBe(0);
      expect(result.current.siblingPosition).toEqual({ current: 1, total: 2 });
      expect(result.current.previousSibling).toBeNull();
      expect(result.current.nextSibling).toBeTruthy();
    });

    it("should handle last sibling with no next", () => {
      const tree = new ChatTreeBuilder()
        .addRoot({ id: "msg-1", role: "user", text: "Question" })
        .addChild("msg-1", {
          id: "msg-2",
          role: "assistant",
          text: "Answer 1",
          created_at: "2024-01-01T10:00:00Z",
        })
        .addChild("msg-1", {
          id: "msg-3",
          role: "assistant",
          text: "Answer 2",
          created_at: "2024-01-01T10:01:00Z",
        })
        .build();

      const lastMessageId = tree.roots[0]!.children[1]?.message.id;

      const { result } = renderHook(() =>
        useBranchNavigation({
          chatTree: tree,
          messageId: lastMessageId,
          onSelectMessage: vi.fn(),
        }),
      );

      expect(result.current.currentIndex).toBe(1);
      expect(result.current.siblingPosition).toEqual({ current: 2, total: 2 });
      expect(result.current.previousSibling).toBeTruthy();
      expect(result.current.nextSibling).toBeNull();
    });

    it("should sort siblings by creation date ascending", () => {
      const tree = new ChatTreeBuilder()
        .addRoot({ id: "msg-1", role: "user", text: "Question" })
        .addChild("msg-1", {
          id: "msg-2",
          role: "assistant",
          text: "Third",
          created_at: "2024-01-01T12:00:00Z",
        })
        .addChild("msg-1", {
          id: "msg-3",
          role: "assistant",
          text: "First",
          created_at: "2024-01-01T10:00:00Z",
        })
        .addChild("msg-1", {
          id: "msg-4",
          role: "assistant",
          text: "Second",
          created_at: "2024-01-01T11:00:00Z",
        })
        .build();

      const { result } = renderHook(() =>
        useBranchNavigation({
          chatTree: tree,
          messageId: tree.roots[0]!.children[0]?.message.id,
          onSelectMessage: vi.fn(),
        }),
      );

      expect(extractDisplayText(result.current.sortedSiblings[0]!.message)).toBe("First");
      expect(extractDisplayText(result.current.sortedSiblings[1]!.message)).toBe("Second");
      expect(extractDisplayText(result.current.sortedSiblings[2]!.message)).toBe("Third");
      expect(result.current.siblingPosition).toEqual({ current: 3, total: 3 });
    });
  });
});
