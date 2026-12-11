/**
 * Test data builders for chat feature tests
 * Provides fluent API for building test messages and chat trees
 */

import { buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import type { MessageRole } from "@/types/api/contracts.gen";
import type { ChatMessageResponse, TextPart } from "@/types/api/types.gen";
import type { ChatTree, ChatTreeNode, Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";

type TestMessageOverrides = Omit<Partial<Message>, "id" | "session_id" | "user_id" | "parent_chat_message_id"> & {
  id: string;
  role: MessageRole;
  text?: string;
  created_at?: string;
  session_id?: string | null;
  user_id?: string | null;
  parent_chat_message_id?: string | null;
};

export const testMessageId = (id: string): MessageId => buildMessageId(id);

/**
 * Creates a test message with all required fields and sensible defaults
 */
export const createTestMessage = (overrides: TestMessageOverrides): Message => {
  const { text, id, session_id, user_id, parent_chat_message_id, ...rest } = overrides;
  const resolvedText = text ?? "";
  return {
    session_id: session_id ? buildSessionId(session_id) : null,
    user_id: user_id ? buildUserId(user_id) : null,
    parent_chat_message_id: parent_chat_message_id ? testMessageId(parent_chat_message_id) : null,
    created_at: "2023-01-01T00:00:00Z",
    parts: [{ type: "text", text: resolvedText } satisfies TextPart],
    isStreaming: false,
    id: testMessageId(id),
    ...rest,
  };
};

type TestApiMessageOverrides = Omit<
  Partial<ChatMessageResponse>,
  "id" | "session_id" | "user_id" | "parent_chat_message_id"
> & {
  id: string;
  role: MessageRole;
  text: string;
  created_at?: string;
  session_id?: string | null;
  user_id?: string | null;
  parent_chat_message_id?: string | null;
};

/**
 * Creates a test API message (ChatMessageResponse) with all required fields
 */
export const createTestApiMessage = (overrides: TestApiMessageOverrides): ChatMessageResponse => {
  const { text, id, session_id, user_id, parent_chat_message_id, ...rest } = overrides;
  return {
    session_id: session_id ? buildSessionId(session_id) : null,
    user_id: user_id ? buildUserId(user_id) : null,
    parent_chat_message_id: parent_chat_message_id ? testMessageId(parent_chat_message_id) : null,
    created_at: "2023-01-01T00:00:00Z",
    parts: [{ type: "text", text } satisfies TextPart],
    id: testMessageId(id),
    ...rest,
  };
};

/**
 * Helper class for building chat trees with fluent API
 * Supports building simple linear conversations or complex branching trees
 */
export class ChatTreeBuilder {
  private nodes: Map<MessageId, ChatTreeNode> = new Map();
  private rootIds: MessageId[] = [];
  private messageCounter = 0;

  /**
   * Adds a root message (message with no parent)
   */
  addRoot(message: Omit<Partial<Message>, "id" | "parent_chat_message_id"> & { id?: string; text?: string }): this {
    const { text, ...messageRest } = message;
    const id = messageRest.id ?? `msg-${this.messageCounter++}`;
    const messageId = testMessageId(id);
    const fallbackText = text ?? `Message ${id}`;
    const fullMessage: Message = {
      ...createTestMessage({
        id,
        role: messageRest.role ?? "user",
        text: fallbackText,
        created_at: messageRest.created_at ?? `2023-01-01T00:00:${String(this.messageCounter).padStart(2, "0")}Z`,
      }),
      ...messageRest,
      id: messageId,
      parent_chat_message_id: null,
    };

    const node: ChatTreeNode = {
      message: fullMessage,
      children: [],
    };

    this.nodes.set(messageId, node);
    this.rootIds.push(messageId);
    return this;
  }

  /**
   * Adds a child message to an existing message
   */
  addChild(
    parentChatMessageId: string,
    message: Omit<Partial<Message>, "id" | "parent_chat_message_id"> & { id?: string; text?: string },
  ): this {
    const parentMessageId = testMessageId(parentChatMessageId);
    const parent = this.nodes.get(parentMessageId);
    if (!parent) {
      throw new Error(`Parent node ${parentChatMessageId} not found`);
    }

    const { text, ...messageRest } = message;
    const id = messageRest.id ?? `msg-${this.messageCounter++}`;
    const messageId = testMessageId(id);
    const fallbackText = text ?? `Message ${id}`;
    const fullMessage: Message = {
      ...createTestMessage({
        id,
        role: messageRest.role ?? "assistant",
        text: fallbackText,
        created_at: messageRest.created_at ?? `2023-01-01T00:00:${String(this.messageCounter).padStart(2, "0")}Z`,
      }),
      ...messageRest,
      id: messageId,
      parent_chat_message_id: parentMessageId,
    };

    const node: ChatTreeNode = {
      message: fullMessage,
      children: [],
    };

    this.nodes.set(messageId, node);
    parent.children.push(node);
    return this;
  }

  /**
   * Adds a linear conversation (alternating user/assistant messages)
   */
  addLinearConversation(messages: string[]): this {
    let parentChatMessageId: string | null = null;

    for (const [index, text] of messages.entries()) {
      const id = `msg-${this.messageCounter++}`;
      const role = index % 2 === 0 ? "user" : "assistant";
      const parts: TextPart[] = [{ type: "text", text }];

      if (parentChatMessageId === null) {
        this.addRoot({ id, role, text, parts });
      } else {
        this.addChild(parentChatMessageId, { id, role, text, parts });
      }

      parentChatMessageId = id;
    }

    return this;
  }

  /**
   * Builds and returns the final ChatTree
   */
  build(): ChatTree {
    const roots = this.rootIds.map((id) => this.nodes.get(id)!);
    return {
      roots,
      nodeMap: new Map(this.nodes),
    };
  }

  /**
   * Returns a specific node by ID
   */
  getNode(id: string): ChatTreeNode | undefined {
    return this.nodes.get(testMessageId(id));
  }

  /**
   * Resets the builder to initial state
   */
  reset(): this {
    this.nodes.clear();
    this.rootIds = [];
    this.messageCounter = 0;
    return this;
  }
}

/**
 * Helper function to create a simple linear chat tree
 * Convenience wrapper around ChatTreeBuilder
 */
export const createLinearChatTree = (messages: string[]): ChatTree => {
  return new ChatTreeBuilder().addLinearConversation(messages).build();
};

/**
 * Helper function to create an empty chat tree
 */
export const createEmptyTestTree = (): ChatTree => ({
  roots: [],
  nodeMap: new Map(),
});

/**
 * Helper class for building API message arrays (flat format)
 */
export class ApiMessageArrayBuilder {
  private messageCounter = 0;

  /**
   * Creates a simple linear array of messages
   */
  buildLinear(messages: string[]): ChatMessageResponse[] {
    const result: ChatMessageResponse[] = [];
    let parentChatMessageId: string | null = null;

    for (const [index, text] of messages.entries()) {
      const id = `msg-${this.messageCounter++}`;
      const role = index % 2 === 0 ? "user" : "assistant";

      result.push(
        createTestApiMessage({
          id,
          role,
          text,
          created_at: `2023-01-01T00:00:${String(this.messageCounter).padStart(2, "0")}Z`,
          parent_chat_message_id: parentChatMessageId,
        }),
      );

      parentChatMessageId = id;
    }

    return result;
  }

  /**
   * Resets the counter
   */
  reset(): this {
    this.messageCounter = 0;
    return this;
  }
}

/**
 * Helper to assert that a value is defined (for type narrowing in tests)
 */
export const assertDefined = <T>(value: T | null | undefined, message = "Expected value to be defined"): T => {
  if (value === null || value === undefined) {
    throw new Error(message);
  }
  return value;
};

/**
 * Helper to assert that a message ID exists
 */
export const assertMessageId = (id: string | null | undefined): string => {
  return assertDefined(id, "Expected message id to be defined");
};
