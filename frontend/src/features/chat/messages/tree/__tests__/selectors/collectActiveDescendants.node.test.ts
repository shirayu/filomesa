import { describe, expect, it } from "vitest";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import { collectActiveDescendantNodes } from "../../selectors";
import { createMultiBranchTree, createSimpleBranchTree } from "../fixtures";

describe("collectActiveDescendantNodes", () => {
  it("collects only the active path after the source message", () => {
    const tree = createMultiBranchTree();

    const descendants = collectActiveDescendantNodes(tree, buildMessageId("1"), buildMessageId("3a"));

    expect(descendants.map((node) => node.message.id)).toEqual([buildMessageId("2a"), buildMessageId("3a")]);
  });

  it("does not collect a source that is outside the active path", () => {
    const tree = createMultiBranchTree();

    const descendants = collectActiveDescendantNodes(tree, buildMessageId("2b"), buildMessageId("3a"));

    expect(descendants).toEqual([]);
  });

  it("returns no descendants for an active leaf", () => {
    const tree = createSimpleBranchTree();

    expect(collectActiveDescendantNodes(tree, buildMessageId("3"), buildMessageId("3"))).toEqual([]);
  });
});
