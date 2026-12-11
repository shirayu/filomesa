import { describe, expect, it } from "vitest";
import { ChatTreeBuilder, testMessageId } from "@/features/chat/test-utils";
import { getOutlineEntries } from "../../selectors";
import { createEmptyTree } from "../fixtures";

describe("getOutlineEntries", () => {
  it("returns an empty array for an empty tree", () => {
    const tree = createEmptyTree();
    expect(getOutlineEntries(tree, null)).toEqual([]);
  });

  it("falls back to the latest leaf branch when leafId is null, matching resolveActiveBranchNodes", () => {
    const tree = new ChatTreeBuilder()
      .addRoot({ id: "m1", role: "user" })
      .addChild("m1", { id: "a1", role: "assistant" })
      .addChild("a1", { id: "m2", role: "user" })
      .build();

    expect(getOutlineEntries(tree, null)).toEqual([
      { messageId: testMessageId("m1"), siblingCount: 1 },
      { messageId: testMessageId("a1"), siblingCount: 1 },
      { messageId: testMessageId("m2"), siblingCount: 1 },
    ]);
  });

  it("falls back to the latest leaf branch when leafId does not resolve in the tree", () => {
    const tree = new ChatTreeBuilder()
      .addRoot({ id: "m1", role: "user" })
      .addChild("m1", { id: "a1", role: "assistant" })
      .build();

    expect(getOutlineEntries(tree, testMessageId("missing"))).toEqual([
      { messageId: testMessageId("m1"), siblingCount: 1 },
      { messageId: testMessageId("a1"), siblingCount: 1 },
    ]);
  });

  it("orders entries root to leaf with siblingCount 1 for a plain unbranched path", () => {
    const tree = new ChatTreeBuilder()
      .addRoot({ id: "m1", role: "user" })
      .addChild("m1", { id: "a1", role: "assistant" })
      .addChild("a1", { id: "m2", role: "user" })
      .build();

    expect(getOutlineEntries(tree, testMessageId("m2"))).toEqual([
      { messageId: testMessageId("m1"), siblingCount: 1 },
      { messageId: testMessageId("a1"), siblingCount: 1 },
      { messageId: testMessageId("m2"), siblingCount: 1 },
    ]);
  });

  it("marks the branch point on the active path with the sibling count, excluding non-active siblings", () => {
    // m1 -> a1 -> m2 -> a2, with a sibling branch m1 -> a1 -> edited-m2 -> edited-a2
    const tree = new ChatTreeBuilder()
      .addRoot({ id: "m1", role: "user" })
      .addChild("m1", { id: "a1", role: "assistant" })
      .addChild("a1", { id: "m2", role: "user" })
      .addChild("m2", { id: "a2", role: "assistant" })
      .addChild("a1", { id: "edited-m2", role: "user" })
      .addChild("edited-m2", { id: "edited-a2", role: "assistant" })
      .build();

    expect(getOutlineEntries(tree, testMessageId("edited-a2"))).toEqual([
      { messageId: testMessageId("m1"), siblingCount: 1 },
      { messageId: testMessageId("a1"), siblingCount: 1 },
      { messageId: testMessageId("edited-m2"), siblingCount: 2 },
      { messageId: testMessageId("edited-a2"), siblingCount: 1 },
    ]);
  });

  it("falls back to root siblingCount when a root message has sibling roots", () => {
    const tree = new ChatTreeBuilder().addRoot({ id: "r1", role: "user" }).addRoot({ id: "r2", role: "user" }).build();

    expect(getOutlineEntries(tree, testMessageId("r1"))).toEqual([{ messageId: testMessageId("r1"), siblingCount: 2 }]);
  });
});
