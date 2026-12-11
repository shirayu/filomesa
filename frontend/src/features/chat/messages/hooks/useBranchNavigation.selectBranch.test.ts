import { renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ChatTreeBuilder, testMessageId } from "@/features/chat/test-utils";
import { useBranchNavigation } from "./useBranchNavigation";

describe("useBranchNavigation - selectBranch", () => {
  it("should select the node's message id", () => {
    const tree = new ChatTreeBuilder()
      .addRoot({ id: "msg-1", role: "user", text: "Question" })
      .addChild("msg-1", { id: "msg-2", role: "assistant", text: "Answer" })
      .build();

    const onSelectMessage = vi.fn();
    const { result } = renderHook(() =>
      useBranchNavigation({
        chatTree: tree,
        messageId: tree.roots[0]!.message.id,
        onSelectMessage,
      }),
    );

    const targetNode = tree.roots[0]!.children[0];
    result.current.selectBranch(targetNode);

    expect(onSelectMessage).toHaveBeenCalledWith(targetNode?.message.id);
  });

  it("should select the latest leaf under the node", () => {
    const tree = new ChatTreeBuilder()
      .addRoot({ id: "msg-1", role: "user", text: "Q1" })
      .addChild("msg-1", { id: "msg-2", role: "assistant", text: "A1" })
      .addChild("msg-2", { id: "msg-3", role: "user", text: "Q2" })
      .addChild("msg-3", { id: "msg-4", role: "assistant", text: "A2" })
      .build();

    const onSelectMessage = vi.fn();
    const { result } = renderHook(() =>
      useBranchNavigation({
        chatTree: tree,
        messageId: tree.roots[0]!.children[0]?.message.id,
        onSelectMessage,
      }),
    );

    // Select the first assistant node, which has children
    const targetNode = tree.roots[0]!.children[0];
    result.current.selectBranch(targetNode);

    // Should select the latest leaf (A2) instead of A1
    const latestLeafId = tree.roots[0]!.children[0]?.children[0]?.children[0]?.message.id;
    expect(onSelectMessage).toHaveBeenCalledWith(latestLeafId);
  });

  it("should navigate to sibling with children and select its latest leaf", () => {
    // Tree structure:
    //        Q1
    //       /  \
    //     A1    A2
    //     |     |
    //     Q2    Q3
    //     |     |
    //     A3    A4
    const tree = new ChatTreeBuilder()
      .addRoot({ id: "msg-1", role: "user", text: "Q1" })
      .addChild("msg-1", {
        id: "msg-2",
        role: "assistant",
        parts: [{ type: "text", text: "A1" }],
        text: "A1",
        created_at: "2024-01-01T10:00:00Z",
      })
      .addChild("msg-2", { id: "msg-3", role: "user", text: "Q2", created_at: "2024-01-01T10:02:00Z" })
      .addChild("msg-3", { id: "msg-4", role: "assistant", text: "A3", created_at: "2024-01-01T10:03:00Z" })
      .addChild("msg-1", {
        id: "msg-5",
        role: "assistant",
        parts: [{ type: "text", text: "A2" }],
        text: "A2",
        created_at: "2024-01-01T10:01:00Z",
      })
      .addChild("msg-5", { id: "msg-6", role: "user", text: "Q3", created_at: "2024-01-01T10:04:00Z" })
      .addChild("msg-6", { id: "msg-7", role: "assistant", text: "A4", created_at: "2024-01-01T10:05:00Z" })
      .build();

    const onSelectMessage = vi.fn();
    const { result } = renderHook(() =>
      useBranchNavigation({
        chatTree: tree,
        messageId: testMessageId("msg-2"), // Currently on A1 branch
        onSelectMessage,
      }),
    );

    // Navigate to next sibling (A2)
    const nextSibling = result.current.nextSibling;
    expect(nextSibling?.message.id).toBe(testMessageId("msg-5"));

    result.current.selectBranch(nextSibling);

    // Should select msg-7 (A4), the latest leaf under A2
    expect(onSelectMessage).toHaveBeenCalledWith(testMessageId("msg-7"));
  });

  it("should navigate between siblings with different depth children", () => {
    // Tree structure:
    //        Q1
    //       /  \
    //     A1    A2
    //           |
    //           Q2
    //           |
    //           A3
    //           |
    //           Q3
    const tree = new ChatTreeBuilder()
      .addRoot({ id: "msg-1", role: "user", text: "Q1" })
      .addChild("msg-1", {
        id: "msg-2",
        role: "assistant",
        parts: [{ type: "text", text: "A1 (no children)" }],
        text: "A1 (no children)",
        created_at: "2024-01-01T10:00:00Z",
      })
      .addChild("msg-1", {
        id: "msg-3",
        role: "assistant",
        parts: [{ type: "text", text: "A2 (has children)" }],
        text: "A2 (has children)",
        created_at: "2024-01-01T10:01:00Z",
      })
      .addChild("msg-3", { id: "msg-4", role: "user", text: "Q2", created_at: "2024-01-01T10:02:00Z" })
      .addChild("msg-4", { id: "msg-5", role: "assistant", text: "A3", created_at: "2024-01-01T10:03:00Z" })
      .addChild("msg-5", { id: "msg-6", role: "user", text: "Q3", created_at: "2024-01-01T10:04:00Z" })
      .build();

    const onSelectMessage = vi.fn();

    // Start from the first sibling (A1 with no children)
    const { result: result1 } = renderHook(() =>
      useBranchNavigation({
        chatTree: tree,
        messageId: testMessageId("msg-2"),
        onSelectMessage,
      }),
    );

    // Navigate to next sibling (A2 with children)
    const nextSibling = result1.current.nextSibling;
    expect(nextSibling?.message.id).toBe(testMessageId("msg-3"));

    result1.current.selectBranch(nextSibling);

    // Should select msg-6 (Q3), the latest leaf under A2
    expect(onSelectMessage).toHaveBeenCalledWith(testMessageId("msg-6"));

    onSelectMessage.mockClear();

    // Now start from the second sibling (A2 with children)
    const { result: result2 } = renderHook(() =>
      useBranchNavigation({
        chatTree: tree,
        messageId: testMessageId("msg-3"),
        onSelectMessage,
      }),
    );

    // Navigate to previous sibling (A1 with no children)
    const prevSibling = result2.current.previousSibling;
    expect(prevSibling?.message.id).toBe(testMessageId("msg-2"));

    result2.current.selectBranch(prevSibling);

    // Should select msg-2 itself (A1 has no children)
    expect(onSelectMessage).toHaveBeenCalledWith(testMessageId("msg-2"));
  });

  it("should select latest leaf among multiple branches in subtree", () => {
    // Tree structure:
    //        Q1
    //        |
    //        A1
    //       /  \
    //     Q2    Q3
    //     |     |
    //     A2    A3 (latest by timestamp)
    const tree = new ChatTreeBuilder()
      .addRoot({ id: "msg-1", role: "user", text: "Q1" })
      .addChild("msg-1", { id: "msg-2", role: "assistant", text: "A1" })
      .addChild("msg-2", {
        id: "msg-3",
        role: "user",
        parts: [{ type: "text", text: "Q2" }],
        text: "Q2",
        created_at: "2024-01-01T10:00:00Z",
      })
      .addChild("msg-3", {
        id: "msg-4",
        role: "assistant",
        parts: [{ type: "text", text: "A2" }],
        text: "A2",
        created_at: "2024-01-01T10:01:00Z",
      })
      .addChild("msg-2", {
        id: "msg-5",
        role: "user",
        parts: [{ type: "text", text: "Q3" }],
        text: "Q3",
        created_at: "2024-01-01T10:02:00Z",
      })
      .addChild("msg-5", {
        id: "msg-6",
        role: "assistant",
        parts: [{ type: "text", text: "A3" }],
        text: "A3",
        created_at: "2024-01-01T10:03:00Z",
      })
      .build();

    const onSelectMessage = vi.fn();
    const { result } = renderHook(() =>
      useBranchNavigation({
        chatTree: tree,
        messageId: tree.roots[0]!.message.id,
        onSelectMessage,
      }),
    );

    // Select A1 which has two branches
    const targetNode = tree.roots[0]!.children[0];
    result.current.selectBranch(targetNode);

    // Should select msg-6 (A3), the latest leaf among all branches
    expect(onSelectMessage).toHaveBeenCalledWith(testMessageId("msg-6"));
  });

  it("should handle null node gracefully", () => {
    const tree = new ChatTreeBuilder().addRoot({ id: "msg-1", role: "user", text: "Question" }).build();

    const onSelectMessage = vi.fn();
    const { result } = renderHook(() =>
      useBranchNavigation({
        chatTree: tree,
        messageId: tree.roots[0]!.message.id,
        onSelectMessage,
      }),
    );

    result.current.selectBranch(null);

    expect(onSelectMessage).not.toHaveBeenCalled();
  });

  it("should handle undefined node gracefully", () => {
    const tree = new ChatTreeBuilder().addRoot({ id: "msg-1", role: "user", text: "Question" }).build();

    const onSelectMessage = vi.fn();
    const { result } = renderHook(() =>
      useBranchNavigation({
        chatTree: tree,
        messageId: tree.roots[0]!.message.id,
        onSelectMessage,
      }),
    );

    result.current.selectBranch(undefined);

    expect(onSelectMessage).not.toHaveBeenCalled();
  });
});
