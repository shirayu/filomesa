import { describe, expect, it } from "vitest";
import { testMessageId } from "@/features/chat/test-utils";
import { findNodeById, findParentNode, getSiblingNodes } from "../../selectors";
import {
  createEmptyTree,
  createMultiBranchTree,
  createMultiRootTree,
  createSimpleBranchTree,
  createSingleMessageTree,
} from "../fixtures";

describe("findNodeById", () => {
  it("should return null for empty tree", () => {
    const tree = createEmptyTree();
    const node = findNodeById(tree, testMessageId("1"));
    expect(node).toBeNull();
  });

  it("should find existing node", () => {
    const tree = createSimpleBranchTree();
    const node = findNodeById(tree, testMessageId("2"));
    expect(node).not.toBeNull();
    expect(node?.message.id).toBe(testMessageId("2"));
  });

  it("should return null for nonexistent node", () => {
    const tree = createSimpleBranchTree();
    const node = findNodeById(tree, testMessageId("nonexistent"));
    expect(node).toBeNull();
  });

  it("should find root node", () => {
    const tree = createSimpleBranchTree();
    const node = findNodeById(tree, testMessageId("1"));
    expect(node).not.toBeNull();
    expect(node?.message.id).toBe(testMessageId("1"));
  });

  it("should find leaf node", () => {
    const tree = createSimpleBranchTree();
    const node = findNodeById(tree, testMessageId("3"));
    expect(node).not.toBeNull();
    expect(node?.children.length).toBe(0);
  });
});

describe("findParentNode", () => {
  it("should return null for root node", () => {
    const tree = createSimpleBranchTree();
    const parent = findParentNode(tree, testMessageId("1"));
    expect(parent).toBeNull();
  });

  it("should find parent of child node", () => {
    const tree = createSimpleBranchTree();
    const parent = findParentNode(tree, testMessageId("2"));
    expect(parent).not.toBeNull();
    expect(parent?.message.id).toBe(testMessageId("1"));
  });

  it("should return null for nonexistent node", () => {
    const tree = createSimpleBranchTree();
    const parent = findParentNode(tree, testMessageId("nonexistent"));
    expect(parent).toBeNull();
  });

  it("should find parent in multi-branch tree", () => {
    const tree = createMultiBranchTree();
    const parent = findParentNode(tree, testMessageId("2a"));
    expect(parent?.message.id).toBe(testMessageId("1"));
  });

  it("should handle grandparent relationship", () => {
    const tree = createSimpleBranchTree();
    const parent = findParentNode(tree, testMessageId("3"));
    expect(parent?.message.id).toBe(testMessageId("2"));
    if (parent?.message.id) {
      const grandparent = findParentNode(tree, parent.message.id);
      expect(grandparent?.message.id).toBe(testMessageId("1"));
    }
  });
});

describe("getSiblingNodes", () => {
  it("should return all roots for root node", () => {
    const tree = createMultiRootTree();
    const siblings = getSiblingNodes(tree, testMessageId("1"));
    expect(siblings.length).toBeGreaterThanOrEqual(2);
    expect(siblings.map((s) => s.message.id)).toContain(testMessageId("1"));
    expect(siblings.map((s) => s.message.id)).toContain(testMessageId("2"));
  });

  it("should return siblings for child node", () => {
    const tree = createMultiBranchTree();
    const siblings = getSiblingNodes(tree, testMessageId("2a"));
    expect(siblings.length).toBe(2);
    expect(siblings.map((s) => s.message.id)).toContain(testMessageId("2a"));
    expect(siblings.map((s) => s.message.id)).toContain(testMessageId("2b"));
  });

  it("should return single node for only child", () => {
    const tree = createSimpleBranchTree();
    const siblings = getSiblingNodes(tree, testMessageId("2"));
    expect(siblings.length).toBe(1);
    expect(siblings[0].message.id).toBe(testMessageId("2"));
  });

  it("should return all roots when nodeId is null", () => {
    const tree = createMultiRootTree();
    const siblings = getSiblingNodes(tree, null);
    expect(siblings.length).toBeGreaterThanOrEqual(2);
  });

  it("should return roots for nonexistent node", () => {
    const tree = createSimpleBranchTree();
    const siblings = getSiblingNodes(tree, testMessageId("nonexistent"));
    expect(siblings).toEqual(tree.roots);
  });

  it("should handle single message tree", () => {
    const tree = createSingleMessageTree();
    const siblings = getSiblingNodes(tree, testMessageId("1"));
    expect(siblings.length).toBe(1);
    expect(siblings[0].message.id).toBe(testMessageId("1"));
  });
});
