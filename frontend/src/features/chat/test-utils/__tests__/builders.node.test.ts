import { describe, expect, it } from "vitest";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import {
  ApiMessageArrayBuilder,
  assertDefined,
  assertMessageId,
  ChatTreeBuilder,
  createEmptyTestTree,
  createLinearChatTree,
  createTestApiMessage,
  createTestMessage,
  testMessageId,
} from "../builders";

describe("Test Builders", () => {
  describe("createTestMessage", () => {
    it("should create a message with required fields", () => {
      const message = createTestMessage({
        id: "msg-1",
        role: "user",
        text: "Hello",
      });

      expect(message.id).toBe(testMessageId("msg-1"));
      expect(message.role).toBe("user");
      expect(extractDisplayText(message)).toBe("Hello");
      expect(message.isStreaming).toBe(false);
      expect(message.session_id).toBe(null);
      expect(message.parent_chat_message_id).toBe(null);
    });

    it("should allow overriding all fields", () => {
      const message = createTestMessage({
        id: "msg-1",
        role: "assistant",
        text: "Response",
        session_id: "session-1",
        parent_chat_message_id: "msg-0",
        created_at: "2024-01-01T00:00:00Z",
      });

      expect(message.session_id).toBe(buildSessionId("session-1"));
      expect(message.parent_chat_message_id).toBe(testMessageId("msg-0"));
      expect(message.created_at).toBe("2024-01-01T00:00:00Z");
    });
  });

  describe("createTestApiMessage", () => {
    it("should create an API message", () => {
      const message = createTestApiMessage({
        id: "msg-1",
        role: "user",
        text: "Hello",
      });

      expect(message.id).toBe(testMessageId("msg-1"));
      expect(message.role).toBe("user");
      expect(extractDisplayText(message)).toBe("Hello");
      expect(message.generation_request == null).toBe(true);
    });
  });

  describe("ChatTreeBuilder", () => {
    it("should build an empty tree", () => {
      const tree = new ChatTreeBuilder().build();

      expect(tree.roots).toHaveLength(0);
      expect(tree.nodeMap.size).toBe(0);
    });

    it("should add a root message", () => {
      const tree = new ChatTreeBuilder().addRoot({ id: "msg-1", role: "user", text: "Hello" }).build();

      expect(tree.roots).toHaveLength(1);
      expect(tree.roots[0].message.id).toBe(testMessageId("msg-1"));
      expect(tree.nodeMap.size).toBe(1);
    });

    it("should add child messages", () => {
      const tree = new ChatTreeBuilder()
        .addRoot({ id: "msg-1", role: "user", text: "Hello" })
        .addChild("msg-1", { id: "msg-2", role: "assistant", text: "Hi" })
        .build();

      expect(tree.roots).toHaveLength(1);
      expect(tree.roots[0].children).toHaveLength(1);
      expect(tree.roots[0].children[0].message.id).toBe(testMessageId("msg-2"));
      expect(tree.nodeMap.size).toBe(2);
    });

    it("should build a linear conversation", () => {
      const tree = new ChatTreeBuilder().addLinearConversation(["Hello", "Hi", "How are you?", "Good"]).build();

      expect(tree.roots).toHaveLength(1);
      expect(tree.nodeMap.size).toBe(4);

      const messages = Array.from(tree.nodeMap.values()).map((node) => node.message);
      expect(messages[0].role).toBe("user");
      expect(messages[1].role).toBe("assistant");
      expect(messages[2].role).toBe("user");
      expect(messages[3].role).toBe("assistant");
    });

    it("should support branching conversations", () => {
      const tree = new ChatTreeBuilder()
        .addRoot({ id: "msg-1", role: "user", text: "Hello" })
        .addChild("msg-1", { id: "msg-2", role: "assistant", text: "Hi" })
        .addChild("msg-1", { id: "msg-3", role: "assistant", text: "Hello!" })
        .build();

      expect(tree.roots).toHaveLength(1);
      expect(tree.roots[0].children).toHaveLength(2);
      expect(tree.nodeMap.size).toBe(3);
    });

    it("should auto-generate IDs if not provided", () => {
      const tree = new ChatTreeBuilder().addRoot({ role: "user", text: "Hello" }).build();

      expect(tree.roots[0].message.id).toBe(testMessageId("msg-0"));
    });

    it("should reset builder state", () => {
      const builder = new ChatTreeBuilder();
      builder.addRoot({ id: "msg-1", role: "user", text: "Hello" });
      builder.reset();
      const tree = builder.build();

      expect(tree.roots).toHaveLength(0);
    });

    it("should allow getting a specific node", () => {
      const builder = new ChatTreeBuilder().addRoot({ id: "msg-1", role: "user", text: "Hello" });

      const node = builder.getNode("msg-1");
      expect(node).toBeDefined();
      if (node) {
        expect(extractDisplayText(node.message)).toBe("Hello");
      }
    });
  });

  describe("createLinearChatTree", () => {
    it("should create a linear tree with convenience function", () => {
      const tree = createLinearChatTree(["Hello", "Hi", "How are you?"]);

      expect(tree.roots).toHaveLength(1);
      expect(tree.nodeMap.size).toBe(3);
    });
  });

  describe("createEmptyTestTree", () => {
    it("should create an empty tree", () => {
      const tree = createEmptyTestTree();

      expect(tree.roots).toHaveLength(0);
      expect(tree.nodeMap.size).toBe(0);
    });
  });

  describe("ApiMessageArrayBuilder", () => {
    it("should build a linear API message array", () => {
      const builder = new ApiMessageArrayBuilder();
      const messages = builder.buildLinear(["Hello", "Hi", "How are you?"]);

      expect(messages).toHaveLength(3);
      expect(messages[0] && extractDisplayText(messages[0])).toBe("Hello");
      expect(messages[0]?.parent_chat_message_id).toBe(null);
      expect(messages[1] && extractDisplayText(messages[1])).toBe("Hi");
      expect(messages[1]?.parent_chat_message_id).toBe(messages[0]?.id);
      expect(messages[2] && extractDisplayText(messages[2])).toBe("How are you?");
      expect(messages[2]?.parent_chat_message_id).toBe(messages[1]?.id);
    });

    it("should handle empty input", () => {
      const builder = new ApiMessageArrayBuilder();
      const messages = builder.buildLinear([]);

      expect(messages).toHaveLength(0);
    });

    it("should reset counter", () => {
      const builder = new ApiMessageArrayBuilder();
      builder.buildLinear(["Hello"]);
      builder.reset();
      const messages = builder.buildLinear(["World"]);

      expect(messages[0]?.id).toBe(testMessageId("msg-0"));
    });
  });

  describe("Assertion helpers", () => {
    describe("assertDefined", () => {
      it("should return value if defined", () => {
        const value = assertDefined("test");
        expect(value).toBe("test");
      });

      it("should throw if value is null", () => {
        expect(() => assertDefined(null)).toThrow("Expected value to be defined");
      });

      it("should throw if value is undefined", () => {
        expect(() => assertDefined(undefined)).toThrow("Expected value to be defined");
      });

      it("should support custom error message", () => {
        expect(() => assertDefined(null, "Custom message")).toThrow("Custom message");
      });
    });

    describe("assertMessageId", () => {
      it("should return ID if defined", () => {
        const id = assertMessageId("msg-1");
        expect(id).toBe("msg-1");
      });

      it("should throw if ID is null", () => {
        expect(() => assertMessageId(null)).toThrow("Expected message id to be defined");
      });
    });
  });
});
