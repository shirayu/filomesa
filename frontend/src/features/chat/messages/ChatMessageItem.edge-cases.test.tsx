import { render } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createRef } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createTestMessage } from "@/features/chat/test-utils";
import { createInvalidPayload } from "@/test/utils/raw-boundary";
import type { ChatTree, Message } from "@/types/chat";
import { type ChatMessageItemFixtureProps, toChatMessageItemProps } from "./__tests__/fixtures/chatMessageItemProps";
import { ChatMessageItem } from "./ChatMessageItem";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

vi.mock("./actions", () => ({
  MessageActionBar: () => <div data-testid="message-action-bar">Action Bar</div>,
}));

vi.mock("./editors", () => ({
  InlineMessageEditor: () => <div data-testid="message-editor">Message Editor</div>,
}));

vi.mock("./branch", () => ({
  BranchToggle: () => <div data-testid="branch-toggle">Branch Toggle</div>,
}));

vi.mock("./details", () => ({
  MessageDetails: () => <div data-testid="message-details">Message Details</div>,
}));

vi.mock("@/components/ui/markdown", () => ({
  Markdown: ({ children }: { children: string }) => <div data-testid="markdown">{children}</div>,
}));

vi.mock("@/lib/datetime", () => ({
  useDateTime: () => ({
    formatDisplay: (date: string) => date,
  }),
}));

vi.mock("@/features/chat/messages/hooks", () => ({
  useBranchNavigation: ({ messageId }: { messageId: string | null }) => {
    const createMockNode = (id: string, textContent: string) => ({
      message: {
        id,
        role: "user" as const,
        text_content: textContent,
        created_at: "2025-01-01T00:00:00Z",
      },
    });

    if (!messageId || messageId.trim().length === 0) {
      return {
        hasSiblings: false,
        sortedSiblings: [],
        currentIndex: -1,
        siblingPosition: null,
        formatPreview: (node: unknown) => {
          if (!node || typeof node !== "object") return "";
          const message = Reflect.get(node, "message");
          if (!message || typeof message !== "object") return "";
          const textContent = Reflect.get(message, "text_content");
          return typeof textContent === "string" ? textContent : "";
        },
        selectBranch: vi.fn(),
      };
    }

    const siblings = [
      createMockNode("msg1", "First message"),
      createMockNode("msg2", "Second message"),
      createMockNode("msg3", "Third message"),
    ];

    const currentIndex = siblings.findIndex((s) => s.message.id === messageId);

    return {
      hasSiblings: siblings.length > 1,
      sortedSiblings: siblings,
      currentIndex,
      siblingPosition: currentIndex >= 0 ? { current: currentIndex + 1, total: siblings.length } : null,
      formatPreview: (node: (typeof siblings)[0]) => node.message.text_content,
      selectBranch: vi.fn(),
    };
  },
}));

const createMockMessage = (overrides?: Partial<Message>): Message => {
  const defaults = {
    id: "msg1",
    role: "user" as const,
    parts: [{ type: "text", text: "Test message content" }],
    text_content: "Test message content",
    created_at: "2025-01-01T00:00:00Z",
    isStreaming: false,
  };
  const merged = { ...defaults, ...overrides };
  const testMessage = createTestMessage({
    id: merged.id ?? "msg1",
    role: merged.role,
    text: merged.text_content,
    created_at: merged.created_at ?? undefined,
  });
  return { ...testMessage, ...overrides };
};

// Deliberately models an invalid raw transport ID at the test boundary.
const createMessageWithRawId = (id: string): Message => {
  const message = createMockMessage();
  Reflect.set(message, "id", id);
  return message;
};

const createMockChatTree = (): ChatTree => ({
  roots: [],
  nodeMap: new Map(),
});

const defaultProps = {
  message: createMockMessage(),
  index: 0,
  chatTree: createMockChatTree(),
  activeMessageId: null,
  isLoading: false,
  streamingMessageId: null,
  regeneratingMessageId: null,
  resendingMessageId: null,
  editingMessageId: null,
  editedContent: "",
  isSavingEdit: false,
  isDiscardDialogOpen: false,
  editTextareaRef: createRef<HTMLTextAreaElement>(),
  onSelectMessage: vi.fn(),
  onCopyMessage: vi.fn(),
  onRegenerate: vi.fn(),
  onContinue: vi.fn(),
  onResendUserMessage: vi.fn(),
  onDeleteMessage: vi.fn(),
  startEdit: vi.fn(),
  setEditedContent: vi.fn(),
  saveEdit: vi.fn(),
  saveEditWithDescendants: vi.fn(),
  saveEditAndSubmit: vi.fn(),
  cancelEdit: vi.fn(),
  confirmDiscard: vi.fn(),
  setIsDiscardDialogOpen: vi.fn(),
  handleEditContainerBlur: vi.fn(),
  registerEditFieldset: vi.fn(),
  setIsAttachMenuOpen: vi.fn(),
  setIsTextAttachmentEditorDirty: vi.fn(),
  canEditMessage: true,
};

const TestChatMessageItem = (props: Partial<ChatMessageItemFixtureProps>) => (
  <ChatMessageItem {...toChatMessageItemProps(defaultProps, props)} />
);

describe("ChatMessageItem edge cases", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  describe("Keyboard navigation", () => {
    it("starts edit on Enter key when editable", async () => {
      const user = userEvent.setup();
      const startEdit = vi.fn();
      const { container } = render(<TestChatMessageItem {...defaultProps} startEdit={startEdit} />);

      const editableDiv = container.querySelector<HTMLElement>('[role="button"]');
      if (!editableDiv) throw new Error("Expected editable message element");
      expect(editableDiv).toBeInTheDocument();

      editableDiv.focus();
      await user.keyboard("{Enter}");

      expect(startEdit).toHaveBeenCalledWith(defaultProps.message);
    });

    it("starts edit on Space key when editable", async () => {
      const user = userEvent.setup();
      const startEdit = vi.fn();
      const { container } = render(<TestChatMessageItem {...defaultProps} startEdit={startEdit} />);

      const editableDiv = container.querySelector<HTMLElement>('[role="button"]');
      if (!editableDiv) throw new Error("Expected editable message element");
      expect(editableDiv).toBeInTheDocument();

      editableDiv.focus();
      await user.keyboard(" ");

      expect(startEdit).toHaveBeenCalledWith(defaultProps.message);
    });
  });

  describe("Invalid message ID handling", () => {
    it("handles null message ID gracefully", () => {
      const messageWithoutId = createMockMessage({ id: createInvalidPayload<Message["id"]>(null) });
      const { container } = render(<TestChatMessageItem {...defaultProps} message={messageWithoutId} />);
      const editableDiv = container.querySelector('[role="button"]');
      expect(editableDiv).not.toBeInTheDocument();
      expect(container.querySelector("[data-prevent-edit]")).toBeInTheDocument();
    });

    it("handles empty string message ID", () => {
      const messageWithEmptyId = createMessageWithRawId("");
      const { container } = render(<TestChatMessageItem {...defaultProps} message={messageWithEmptyId} />);
      const editableDiv = container.querySelector('[role="button"]');
      expect(editableDiv).not.toBeInTheDocument();
      expect(container.querySelector("[data-prevent-edit]")).toBeInTheDocument();
    });

    it("handles whitespace-only message ID", () => {
      const messageWithWhitespaceId = createMessageWithRawId("   ");
      const { container } = render(<TestChatMessageItem {...defaultProps} message={messageWithWhitespaceId} />);
      expect(container.querySelector("[data-prevent-edit]")).toBeInTheDocument();
    });
  });
});
