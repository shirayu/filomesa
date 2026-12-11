import { describe, expect, it } from "vitest";
import { testMessageId } from "@/features/chat/test-utils";
import { createInvalidPayload } from "@/test/utils/raw-boundary";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import type { ChatTree, ChatTreeNode } from "@/types/chat";
import {
  findLatestLeafId,
  findLatestLeafIdUnderNode,
  findLatestLeafNode,
  findLatestLeafNodeInSubtree,
} from "../../selectors";
import {
  createDeepTree,
  createEmptyTree,
  createMultiBranchTree,
  createSimpleBranchTree,
  createSingleMessageTree,
} from "../fixtures";

const invalidNode = (message: unknown, children: unknown): ChatTreeNode => {
  const node: ChatTreeNode = Object.create(null);
  Reflect.set(node, "message", message);
  Reflect.set(node, "children", children);
  return node;
};

describe("findLatestLeafNode", () => {
  it("should return null for empty tree", () => {
    const tree = createEmptyTree();
    const leaf = findLatestLeafNode(tree);
    expect(leaf).toBeNull();
  });

  it("should find latest leaf in single branch", () => {
    const tree = createSimpleBranchTree();
    const leaf = findLatestLeafNode(tree);
    expect(leaf?.message.id).toBe(testMessageId("3"));
  });

  it("should find latest leaf in multi-branch tree", () => {
    const tree = createMultiBranchTree();
    const leaf = findLatestLeafNode(tree);
    expect(leaf).not.toBeNull();
    expect(leaf?.children.length).toBe(0);
  });

  it("should handle single message tree", () => {
    const tree = createSingleMessageTree();
    const leaf = findLatestLeafNode(tree);
    expect(leaf?.message.id).toBe(testMessageId("1"));
  });

  it("should return the last root node if no leaf nodes are found (e.g. invalid tree structure)", () => {
    const children = Object.create(Array.prototype, {
      length: { value: 1 },
      [Symbol.iterator]: {
        value: function* () {
          // yield nothing to prevent pushing to stack and infinite loop
        },
      },
    });
    const rootNode = invalidNode(
      { id: "root", parent_chat_message_id: null, created_at: "2026-07-02T12:00:00Z" },
      children,
    );
    const tree: ChatTree = {
      roots: [rootNode],
      nodeMap: new Map([[testMessageId("root"), rootNode]]),
    };
    const leaf = findLatestLeafNode(tree);
    expect(leaf).toBe(rootNode);
  });

  it("should pick the second-visited leaf when siblings share the same timestamp (last-wins tie-break)", () => {
    const leaf1 = invalidNode({ id: "leaf1", parent_chat_message_id: "root", created_at: "2026-07-02T12:00:00Z" }, []);
    const leaf2 = invalidNode({ id: "leaf2", parent_chat_message_id: "root", created_at: "2026-07-02T12:00:00Z" }, []);
    const rootNode = invalidNode({ id: "root", parent_chat_message_id: null, created_at: "2026-07-02T11:00:00Z" }, [
      leaf1,
      leaf2,
    ]);
    const tree: ChatTree = {
      roots: [rootNode],
      nodeMap: new Map([
        [testMessageId("root"), rootNode],
        [testMessageId("leaf1"), leaf1],
        [testMessageId("leaf2"), leaf2],
      ]),
    };
    const leaf = findLatestLeafNode(tree);
    expect(leaf?.message.id).toBe("leaf2");
  });
});

describe("findLatestLeafId", () => {
  it("should return null for empty tree", () => {
    const tree = createEmptyTree();
    const leafId = findLatestLeafId(tree);
    expect(leafId).toBeNull();
  });

  it("should return cached latestLeafId if defined", () => {
    const tree = createSimpleBranchTree();
    tree.latestLeafId = buildMessageId("cached-leaf-id");
    const leafId = findLatestLeafId(tree);
    expect(leafId).toBe(buildMessageId("cached-leaf-id"));
  });

  it("should find latest leaf ID in single branch", () => {
    const tree = createSimpleBranchTree();
    const leafId = findLatestLeafId(tree);
    expect(leafId).toBe(testMessageId("3"));
  });

  it("should find latest leaf ID in multi-branch tree", () => {
    const tree = createMultiBranchTree();
    const leafId = findLatestLeafId(tree);
    expect(leafId).not.toBeNull();
  });

  it("should handle single message tree", () => {
    const tree = createSingleMessageTree();
    const leafId = findLatestLeafId(tree);
    expect(leafId).toBe(testMessageId("1"));
  });
});

describe("findLatestLeafNodeInSubtree", () => {
  it("should return node itself if it has no children", () => {
    const tree = createSimpleBranchTree();
    const node = tree.nodeMap.get(testMessageId("3"));
    expect(node).toBeDefined();
    const leaf = findLatestLeafNodeInSubtree(node!);
    expect(leaf.message.id).toBe(testMessageId("3"));
  });

  it("should find latest leaf in subtree with children", () => {
    const tree = createMultiBranchTree();
    const node = tree.nodeMap.get(testMessageId("1"));
    expect(node).toBeDefined();
    const leaf = findLatestLeafNodeInSubtree(node!);
    expect(leaf.children.length).toBe(0);
  });

  it("should handle deep subtree", () => {
    const tree = createDeepTree();
    const node = tree.nodeMap.get(testMessageId("1"));
    expect(node).toBeDefined();
    const leaf = findLatestLeafNodeInSubtree(node!);
    expect(leaf.message.id).toBe(testMessageId("5"));
  });

  it("should pick the first-visited leaf when siblings share the same timestamp (first-wins tie-break)", () => {
    const leaf1 = invalidNode({ id: "leaf1", parent_chat_message_id: "root", created_at: "2026-07-02T12:00:00Z" }, []);
    const leaf2 = invalidNode({ id: "leaf2", parent_chat_message_id: "root", created_at: "2026-07-02T12:00:00Z" }, []);
    const rootNode = invalidNode({ id: "root", parent_chat_message_id: null, created_at: "2026-07-02T11:00:00Z" }, [
      leaf1,
      leaf2,
    ]);
    const leaf = findLatestLeafNodeInSubtree(rootNode);
    expect(leaf.message.id).toBe("leaf1");
  });
});

describe("findLatestLeafIdUnderNode", () => {
  it("should return node ID if it has no children", () => {
    const tree = createSimpleBranchTree();
    const node = tree.nodeMap.get(testMessageId("3"));
    expect(node).toBeDefined();
    const leafId = findLatestLeafIdUnderNode(node!);
    expect(leafId).toBe(testMessageId("3"));
  });

  it("should find latest leaf ID under node with children", () => {
    const tree = createMultiBranchTree();
    const node = tree.nodeMap.get(testMessageId("1"));
    expect(node).toBeDefined();
    const leafId = findLatestLeafIdUnderNode(node!);
    expect(leafId).not.toBeNull();
  });

  it("should handle deep tree", () => {
    const tree = createDeepTree();
    const node = tree.nodeMap.get(testMessageId("1"));
    expect(node).toBeDefined();
    const leafId = findLatestLeafIdUnderNode(node!);
    expect(leafId).toBe(testMessageId("5"));
  });

  it("should throw if the leaf message ID is missing", () => {
    const node = createInvalidPayload<ChatTreeNode>({
      message: { id: "missing" },
      children: [],
    });
    Reflect.set(node.message, "id", undefined);
    expect(() => findLatestLeafIdUnderNode(node)).toThrow();
  });
});
