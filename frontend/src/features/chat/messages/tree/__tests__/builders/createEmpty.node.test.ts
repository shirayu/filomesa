import { describe, expect, it } from "vitest";
import { createEmptyChatTree } from "../../builders";

describe("createEmptyChatTree", () => {
  it("should create an empty tree", () => {
    const tree = createEmptyChatTree();
    expect(tree.roots).toEqual([]);
    expect(tree.nodeMap.size).toBe(0);
  });
});
