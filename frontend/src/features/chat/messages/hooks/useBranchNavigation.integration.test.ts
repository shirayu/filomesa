import { renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { removeMessageFromChatTree } from "@/features/chat/hooks/internal/chatStateHelpers";
import { ChatTreeBuilder, testMessageId } from "@/features/chat/test-utils";
import { useBranchNavigation } from "./useBranchNavigation";

describe("useBranchNavigation - Integration Tests", () => {
  describe("Navigation after message deletion", () => {
    it("should handle navigation when current message is deleted", () => {
      const tree = new ChatTreeBuilder()
        .addRoot({ id: "msg1", role: "user", text: "Question" })
        .addChild("msg1", {
          id: "msg2",
          role: "assistant",
          parts: [{ type: "text", text: "Answer A" }],
          text: "Answer A",
          created_at: "2024-01-01T10:00:00Z",
        })
        .addChild("msg1", {
          id: "msg3",
          role: "assistant",
          parts: [{ type: "text", text: "Answer B" }],
          text: "Answer B",
          created_at: "2024-01-01T10:01:00Z",
        })
        .build();

      const onSelectMessage = vi.fn();
      const { result, rerender } = renderHook(
        ({ messageId, chatTree }) =>
          useBranchNavigation({
            chatTree,
            messageId: messageId,
            onSelectMessage,
          }),
        {
          initialProps: {
            messageId: testMessageId("msg2"),
            chatTree: tree,
          },
        },
      );

      // Initially on msg2 with msg3 as next sibling
      expect(result.current.currentIndex).toBe(0);
      expect(result.current.nextSibling?.message.id).toBe(testMessageId("msg3"));

      // Delete msg2 and update tree
      const updatedTree = removeMessageFromChatTree(tree, testMessageId("msg2"));

      // Re-render with updated tree and navigate to remaining sibling
      rerender({
        messageId: testMessageId("msg3"),
        chatTree: updatedTree,
      });

      // After deletion, msg3 is now the only sibling
      expect(result.current.currentIndex).toBe(0);
      expect(result.current.previousSibling).toBeNull();
      expect(result.current.nextSibling).toBeNull();
      expect(result.current.hasSiblings).toBe(false);
    });

    it("should handle navigation when sibling with children is deleted", () => {
      const tree = new ChatTreeBuilder()
        .addRoot({ id: "msg1", role: "user", text: "Question" })
        .addChild("msg1", {
          id: "msg2",
          role: "assistant",
          parts: [{ type: "text", text: "Answer A" }],
          text: "Answer A",
          created_at: "2024-01-01T10:00:00Z",
        })
        .addChild("msg1", {
          id: "msg3",
          role: "assistant",
          parts: [{ type: "text", text: "Answer B" }],
          text: "Answer B",
          created_at: "2024-01-01T10:01:00Z",
        })
        .addChild("msg3", {
          id: "msg4",
          role: "user",
          parts: [{ type: "text", text: "Follow up" }],
          text: "Follow up",
          created_at: "2024-01-01T10:02:00Z",
        })
        .addChild("msg4", {
          id: "msg5",
          role: "assistant",
          parts: [{ type: "text", text: "Final answer" }],
          text: "Final answer",
          created_at: "2024-01-01T10:03:00Z",
        })
        .build();

      const onSelectMessage = vi.fn();
      const { result, rerender } = renderHook(
        ({ messageId, chatTree }) =>
          useBranchNavigation({
            chatTree,
            messageId: messageId,
            onSelectMessage,
          }),
        {
          initialProps: {
            messageId: testMessageId("msg2"),
            chatTree: tree,
          },
        },
      );

      // Initially msg3 (with children) is next sibling
      expect(result.current.nextSibling?.message.id).toBe(testMessageId("msg3"));

      // Navigate to next sibling (should select latest leaf msg5)
      result.current.selectBranch(result.current.nextSibling);
      expect(onSelectMessage).toHaveBeenCalledWith(testMessageId("msg5"));

      // Delete msg3 branch (removes msg3, msg4, msg5)
      const updatedTree = removeMessageFromChatTree(tree, testMessageId("msg3"));

      // Re-render with updated tree
      rerender({
        messageId: testMessageId("msg2"),
        chatTree: updatedTree,
      });

      // After deletion, msg2 should be the only sibling
      expect(result.current.hasSiblings).toBe(false);
      expect(result.current.nextSibling).toBeNull();
    });

    it("should handle deletion of middle sibling in three-way branch", () => {
      const tree = new ChatTreeBuilder()
        .addRoot({ id: "msg1", role: "user", text: "Question" })
        .addChild("msg1", {
          id: "msg2",
          role: "assistant",
          parts: [{ type: "text", text: "Answer A" }],
          text: "Answer A",
          created_at: "2024-01-01T10:00:00Z",
        })
        .addChild("msg1", {
          id: "msg3",
          role: "assistant",
          parts: [{ type: "text", text: "Answer B" }],
          text: "Answer B",
          created_at: "2024-01-01T10:01:00Z",
        })
        .addChild("msg1", {
          id: "msg4",
          role: "assistant",
          parts: [{ type: "text", text: "Answer C" }],
          text: "Answer C",
          created_at: "2024-01-01T10:02:00Z",
        })
        .build();

      const onSelectMessage = vi.fn();
      const { result, rerender } = renderHook(
        ({ messageId, chatTree }) =>
          useBranchNavigation({
            chatTree,
            messageId: messageId,
            onSelectMessage,
          }),
        {
          initialProps: {
            messageId: testMessageId("msg3"),
            chatTree: tree,
          },
        },
      );

      // Initially on msg3 (middle sibling)
      expect(result.current.currentIndex).toBe(1);
      expect(result.current.previousSibling?.message.id).toBe(testMessageId("msg2"));
      expect(result.current.nextSibling?.message.id).toBe(testMessageId("msg4"));

      // Delete middle sibling
      const updatedTree = removeMessageFromChatTree(tree, testMessageId("msg3"));

      // Re-render on first remaining sibling
      rerender({
        messageId: testMessageId("msg2"),
        chatTree: updatedTree,
      });

      // After deletion, should have msg2 and msg4 remaining
      expect(result.current.sortedSiblings).toHaveLength(2);
      expect(result.current.currentIndex).toBe(0);
      expect(result.current.nextSibling?.message.id).toBe(testMessageId("msg4"));
    });
  });

  describe("Navigation with dynamic tree updates", () => {
    it("should handle adding new sibling and navigating to it", () => {
      let tree = new ChatTreeBuilder()
        .addRoot({ id: "msg1", role: "user", text: "Question" })
        .addChild("msg1", {
          id: "msg2",
          role: "assistant",
          parts: [{ type: "text", text: "Answer A" }],
          text: "Answer A",
          created_at: "2024-01-01T10:00:00Z",
        })
        .build();

      const onSelectMessage = vi.fn();
      const { result, rerender } = renderHook(
        ({ messageId, chatTree }) =>
          useBranchNavigation({
            chatTree,
            messageId: messageId,
            onSelectMessage,
          }),
        {
          initialProps: {
            messageId: testMessageId("msg2"),
            chatTree: tree,
          },
        },
      );

      // Initially no siblings
      expect(result.current.hasSiblings).toBe(false);

      // Add a new sibling
      tree = new ChatTreeBuilder()
        .addRoot({ id: "msg1", role: "user", text: "Question" })
        .addChild("msg1", {
          id: "msg2",
          role: "assistant",
          parts: [{ type: "text", text: "Answer A" }],
          text: "Answer A",
          created_at: "2024-01-01T10:00:00Z",
        })
        .addChild("msg1", {
          id: "msg3",
          role: "assistant",
          parts: [{ type: "text", text: "Answer B" }],
          text: "Answer B",
          created_at: "2024-01-01T10:01:00Z",
        })
        .build();

      rerender({
        messageId: testMessageId("msg2"),
        chatTree: tree,
      });

      // Now has sibling
      expect(result.current.hasSiblings).toBe(true);
      expect(result.current.nextSibling?.message.id).toBe(testMessageId("msg3"));

      // Navigate to new sibling
      result.current.selectBranch(result.current.nextSibling);
      expect(onSelectMessage).toHaveBeenCalledWith(testMessageId("msg3"));
    });

    it("should maintain correct navigation state when tree is rebuilt", () => {
      const tree1 = new ChatTreeBuilder()
        .addRoot({ id: "msg1", role: "user", text: "Question" })
        .addChild("msg1", {
          id: "msg2",
          role: "assistant",
          parts: [{ type: "text", text: "Answer A" }],
          text: "Answer A",
          created_at: "2024-01-01T10:00:00Z",
        })
        .addChild("msg1", {
          id: "msg3",
          role: "assistant",
          parts: [{ type: "text", text: "Answer B" }],
          text: "Answer B",
          created_at: "2024-01-01T10:01:00Z",
        })
        .build();

      const onSelectMessage = vi.fn();
      const { result, rerender } = renderHook(
        ({ messageId, chatTree }) =>
          useBranchNavigation({
            chatTree,
            messageId: messageId,
            onSelectMessage,
          }),
        {
          initialProps: {
            messageId: testMessageId("msg2"),
            chatTree: tree1,
          },
        },
      );

      const firstNextSibling = result.current.nextSibling;
      expect(firstNextSibling?.message.id).toBe(testMessageId("msg3"));

      // Rebuild tree with same structure (simulates refresh)
      const tree2 = new ChatTreeBuilder()
        .addRoot({ id: "msg1", role: "user", text: "Question" })
        .addChild("msg1", {
          id: "msg2",
          role: "assistant",
          parts: [{ type: "text", text: "Answer A" }],
          text: "Answer A",
          created_at: "2024-01-01T10:00:00Z",
        })
        .addChild("msg1", {
          id: "msg3",
          role: "assistant",
          parts: [{ type: "text", text: "Answer B" }],
          text: "Answer B",
          created_at: "2024-01-01T10:01:00Z",
        })
        .build();

      rerender({
        messageId: testMessageId("msg2"),
        chatTree: tree2,
      });

      // Navigation state should be consistent
      expect(result.current.currentIndex).toBe(0);
      expect(result.current.nextSibling?.message.id).toBe(testMessageId("msg3"));
      expect(result.current.hasSiblings).toBe(true);
    });
  });

  describe("Edge cases with complex trees", () => {
    it("should handle empty sibling when parent has null child array", () => {
      const tree = new ChatTreeBuilder().addRoot({ id: "msg1", role: "user", text: "Question" }).build();

      const { result } = renderHook(() =>
        useBranchNavigation({
          chatTree: tree,
          messageId: testMessageId("msg1"),
          onSelectMessage: vi.fn(),
        }),
      );

      expect(result.current.hasSiblings).toBe(false);
      expect(result.current.sortedSiblings).toHaveLength(1);
      expect(result.current.previousSibling).toBeNull();
      expect(result.current.nextSibling).toBeNull();
    });
  });

  describe("Performance and memoization", () => {
    it("should not recompute siblings when tree and messageId remain unchanged", () => {
      const tree = new ChatTreeBuilder()
        .addRoot({ id: "msg1", role: "user", text: "Question" })
        .addChild("msg1", {
          id: "msg2",
          role: "assistant",
          parts: [{ type: "text", text: "Answer A" }],
          text: "Answer A",
          created_at: "2024-01-01T10:00:00Z",
        })
        .addChild("msg1", {
          id: "msg3",
          role: "assistant",
          parts: [{ type: "text", text: "Answer B" }],
          text: "Answer B",
          created_at: "2024-01-01T10:01:00Z",
        })
        .build();

      const { result, rerender } = renderHook(() =>
        useBranchNavigation({
          chatTree: tree,
          messageId: testMessageId("msg2"),
          onSelectMessage: vi.fn(),
        }),
      );

      const firstSiblings = result.current.sortedSiblings;
      const firstPreviousSibling = result.current.previousSibling;
      const firstNextSibling = result.current.nextSibling;

      // Re-render with same props
      rerender();

      // Should return same references (memoized)
      expect(result.current.sortedSiblings).toBe(firstSiblings);
      expect(result.current.previousSibling).toBe(firstPreviousSibling);
      expect(result.current.nextSibling).toBe(firstNextSibling);
    });
  });
});
