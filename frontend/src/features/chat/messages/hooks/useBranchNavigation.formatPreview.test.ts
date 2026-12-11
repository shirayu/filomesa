import { renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ChatTreeBuilder } from "@/features/chat/test-utils";
import { useBranchNavigation } from "./useBranchNavigation";

describe("useBranchNavigation - formatPreview", () => {
  it("should return full content for short messages", () => {
    const tree = new ChatTreeBuilder().addRoot({ id: "msg-1", role: "user", text: "Short" }).build();

    const { result } = renderHook(() =>
      useBranchNavigation({
        chatTree: tree,
        messageId: tree.roots[0]!.message.id,
        onSelectMessage: vi.fn(),
      }),
    );

    expect(result.current.formatPreview(tree.roots[0]!)).toBe("Short");
  });

  it("should truncate long messages to 32 characters", () => {
    const longContent = "This is a very long message that exceeds thirty-two characters";
    const tree = new ChatTreeBuilder().addRoot({ id: "msg-1", role: "user", text: longContent }).build();

    const { result } = renderHook(() =>
      useBranchNavigation({
        chatTree: tree,
        messageId: tree.roots[0]!.message.id,
        onSelectMessage: vi.fn(),
      }),
    );

    const preview = result.current.formatPreview(tree.roots[0]!);
    expect(preview).toBe("This is a very long message that...");
    expect(preview.length).toBe(35); // 32 + "..."
  });

  it("should handle empty content with default label", () => {
    const tree = new ChatTreeBuilder().addRoot({ id: "msg-1", role: "user", text: "" }).build();

    const { result } = renderHook(() =>
      useBranchNavigation({
        chatTree: tree,
        messageId: tree.roots[0]!.message.id,
        onSelectMessage: vi.fn(),
      }),
    );

    expect(result.current.formatPreview(tree.roots[0]!)).toBe("Empty content");
  });

  it("should use custom empty content label", () => {
    const tree = new ChatTreeBuilder().addRoot({ id: "msg-1", role: "user", text: "  " }).build();

    const { result } = renderHook(() =>
      useBranchNavigation({
        chatTree: tree,
        messageId: tree.roots[0]!.message.id,
        onSelectMessage: vi.fn(),
        emptyContentLabel: "No content",
      }),
    );

    expect(result.current.formatPreview(tree.roots[0]!)).toBe("No content");
  });

  it("should trim whitespace before checking length", () => {
    const tree = new ChatTreeBuilder().addRoot({ id: "msg-1", role: "user", text: "  Hello  " }).build();

    const { result } = renderHook(() =>
      useBranchNavigation({
        chatTree: tree,
        messageId: tree.roots[0]!.message.id,
        onSelectMessage: vi.fn(),
      }),
    );

    expect(result.current.formatPreview(tree.roots[0]!)).toBe("Hello");
  });
});
