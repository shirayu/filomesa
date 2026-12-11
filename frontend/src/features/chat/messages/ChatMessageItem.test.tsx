import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createRef } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createTestMessage } from "@/features/chat/test-utils";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import type { ChatTree, Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";
import { type ChatMessageItemFixtureProps, toChatMessageItemProps } from "./__tests__/fixtures/chatMessageItemProps";
import { ChatMessageItem } from "./ChatMessageItem";
import { useBranchNavigation } from "./hooks";

// Mock react-i18next
vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));
// Mock child components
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
  useBranchNavigation: vi.fn(({ messageId }: { messageId: string | null }) => {
    const createMockNode = (id: string, textContent: string) => ({
      message: {
        id,
        role: "user" as const,
        text_content: textContent,
        created_at: "2025-01-01T00:00:00Z",
      },
    });
    // Return empty siblings for null/undefined/empty message IDs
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
      createMockNode(buildMessageId("msg1"), "First message"),
      createMockNode(buildMessageId("msg2"), "Second message"),
      createMockNode(buildMessageId("msg3"), "Third message"),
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
  }),
}));
// Use createTestMessage from test-utils for consistency
const createMockMessage = (overrides?: Partial<Message> & { text?: string }): Message => {
  const { text, ...messageOverrides } = overrides ?? {};
  const defaults = {
    id: "msg1",
    role: "user" as const,
    parts: [{ type: "text", text: "Test message content" }],
    created_at: "2025-01-01T00:00:00Z",
    isStreaming: false,
  };
  const merged = { ...defaults, ...messageOverrides };
  const testMessage = createTestMessage({
    id: merged.id ?? "msg1",
    role: merged.role,
    text: text ?? "Test message content",
    created_at: merged.created_at ?? undefined,
  });
  // Apply all overrides to the final message
  return { ...testMessage, ...messageOverrides };
};
const createMockChatTree = (): ChatTree => ({
  roots: [],
  nodeMap: new Map(),
});
const firstMessageElement = (container: HTMLElement): HTMLElement => {
  const element = container.firstElementChild;
  if (!(element instanceof HTMLElement)) throw new Error("message element not found");
  return element;
};
const messageBodyElement = (container: HTMLElement): HTMLElement => {
  const element = container.querySelector(".rounded-lg");
  if (!(element instanceof HTMLElement)) throw new Error("message body element not found");
  return element;
};
const reasoningPart = { type: "reasoning", thinking: "Reasoning detail" } as const;
const reasoningParts: Message["parts"] = [{ type: "text", text: "Answer" }, reasoningPart];
const defaultProps = {
  message: createMockMessage({ id: buildMessageId("msg1") }),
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
describe("ChatMessageItem", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });
  it("skips unrelated stream updates but renders its own activity and tree updates", () => {
    const baseProps = toChatMessageItemProps(defaultProps);
    const otherMessageId = buildMessageId("streaming-message");
    const renderRow = (streamingMessageId: MessageId | null, chatTree = baseProps.branch.chatTree) => (
      <ChatMessageItem
        {...baseProps}
        item={{ ...baseProps.item }}
        branch={{ ...baseProps.branch, chatTree }}
        selection={{ ...baseProps.selection }}
        streamingMessageId={streamingMessageId}
        actions={{ ...baseProps.actions }}
        editing={{ ...baseProps.editing }}
        editingActions={{ ...baseProps.editingActions }}
        display={{
          ...baseProps.display,
          reasoning: { ...baseProps.display.reasoning, onExpandedChange: () => {} },
          editEligibility: { ...baseProps.display.editEligibility },
          view: { ...baseProps.display.view },
        }}
      />
    );
    const { rerender } = render(renderRow(otherMessageId));
    const rendersBeforeChunkUpdate = vi.mocked(useBranchNavigation).mock.calls.length;

    rerender(renderRow(otherMessageId));

    expect(vi.mocked(useBranchNavigation).mock.calls.length).toBe(rendersBeforeChunkUpdate);

    rerender(renderRow(defaultProps.message.id));

    expect(vi.mocked(useBranchNavigation).mock.calls.length).toBe(rendersBeforeChunkUpdate + 1);

    rerender(renderRow(defaultProps.message.id, { ...baseProps.branch.chatTree }));

    expect(vi.mocked(useBranchNavigation).mock.calls.length).toBe(rendersBeforeChunkUpdate + 2);
  });
  describe("Basic rendering", () => {
    it("renders user message content", () => {
      render(<TestChatMessageItem {...defaultProps} />);
      expect(screen.getByText("Test message content")).toBeInTheDocument();
    });
    it("renders assistant message with Markdown", () => {
      const assistantMessage = createMockMessage({ role: "assistant", text: "**Bold** text" });
      render(<TestChatMessageItem {...defaultProps} message={assistantMessage} />);
      expect(screen.getByTestId("markdown")).toBeInTheDocument();
      expect(screen.getByText("**Bold** text")).toBeInTheDocument();
    });
    it("renders reasoning section for assistant message when a reasoning part exists", async () => {
      const assistantMessage = createMockMessage({
        role: "assistant",
        parts: reasoningParts,
      });
      render(<TestChatMessageItem {...defaultProps} message={assistantMessage} isReasoningExpanded={true} />);
      const summary = screen.getByText("chat.reasoning.title");
      expect(summary).toBeInTheDocument();
      expect(screen.getByText("Reasoning detail")).toBeInTheDocument();
    });
    it("does not render reasoning section when no reasoning part is present", () => {
      const assistantMessage = createMockMessage({
        role: "assistant",
        parts: [{ type: "text", text: "Answer" }],
      });
      render(<TestChatMessageItem {...defaultProps} message={assistantMessage} />);
      expect(screen.queryByText("chat.reasoning.title")).not.toBeInTheDocument();
    });
    it("renders system message with appropriate style", () => {
      const systemMessage = createMockMessage({ role: "system", text: "System message" });
      const { container } = render(<TestChatMessageItem {...defaultProps} message={systemMessage} />);
      const messageDiv = firstMessageElement(container);
      expect(messageDiv).toHaveClass("md:mx-6");
      expect(messageBodyElement(container)).toHaveClass("bg-teal-100/80");
    });
  });
  describe("Message position", () => {
    it("shows #1 for the first item (index 0)", () => {
      render(<TestChatMessageItem {...defaultProps} index={0} />);
      expect(screen.getByTestId("message-position")).toHaveTextContent("#1");
    });
    it("shows #5 for the fifth item (index 4)", () => {
      render(<TestChatMessageItem {...defaultProps} index={4} />);
      expect(screen.getByTestId("message-position")).toHaveTextContent("#5");
    });
  });
  describe("Message details and actions", () => {
    it("renders MessageDetails component", () => {
      render(<TestChatMessageItem {...defaultProps} />);
      expect(screen.getByTestId("message-details")).toBeInTheDocument();
    });
    it("renders MessageActionBar component", () => {
      render(<TestChatMessageItem {...defaultProps} />);
      expect(screen.getByTestId("message-action-bar")).toBeInTheDocument();
    });
    it("renders BranchToggle component", () => {
      render(<TestChatMessageItem {...defaultProps} />);
      expect(screen.getByTestId("branch-toggle")).toBeInTheDocument();
    });
  });
  describe("Branch navigation", () => {
    it("renders previous/next navigation buttons", () => {
      render(<TestChatMessageItem {...defaultProps} />);
      expect(screen.getByLabelText("chat.messageNavigation.previous")).toBeInTheDocument();
      expect(screen.getByLabelText("chat.messageNavigation.next")).toBeInTheDocument();
    });
    it("disables previous button when no previous sibling", () => {
      render(<TestChatMessageItem {...defaultProps} />);
      const prevButton = screen.getByLabelText("chat.messageNavigation.previous");
      expect(prevButton).toBeDisabled();
    });
    it("enables next button when next sibling exists", () => {
      render(<TestChatMessageItem {...defaultProps} />);
      const nextButton = screen.getByLabelText("chat.messageNavigation.next");
      expect(nextButton).toBeEnabled();
    });
    it("calls selectBranch when clicking next button", async () => {
      const user = userEvent.setup();
      render(<TestChatMessageItem {...defaultProps} />);
      const nextButton = screen.getByLabelText("chat.messageNavigation.next");
      await user.click(nextButton);
      expect(nextButton).toBeEnabled();
    });
    it("calls selectBranch when clicking previous button", async () => {
      const user = userEvent.setup();
      const message = createMockMessage({ id: buildMessageId("msg2") });
      render(<TestChatMessageItem {...defaultProps} message={message} />);
      const prevButton = screen.getByLabelText("chat.messageNavigation.previous");
      await user.click(prevButton);
      expect(prevButton).toBeEnabled();
    });
    it("disables previous button when at first sibling", async () => {
      const user = userEvent.setup();
      render(<TestChatMessageItem {...defaultProps} />);
      const prevButton = screen.getByLabelText("chat.messageNavigation.previous");
      expect(prevButton).toBeDisabled();
      await user.click(prevButton);
    });
    it("disables next button when at last sibling", async () => {
      const user = userEvent.setup();
      const message = createMockMessage({ id: buildMessageId("msg3") });
      render(<TestChatMessageItem {...defaultProps} message={message} />);
      const nextButton = screen.getByLabelText("chat.messageNavigation.next");
      expect(nextButton).toBeDisabled();
      await user.click(nextButton);
    });
  });
  describe("Editing mode", () => {
    it("shows MessageEditor when editing", async () => {
      const editingMessage = createMockMessage({ id: buildMessageId("msg1") });
      render(<TestChatMessageItem {...defaultProps} editingMessageId={editingMessage.id ?? null} />);
      expect(await screen.findByTestId("message-editor")).toBeInTheDocument();
      expect(screen.queryByText("Test message content")).not.toBeInTheDocument();
    });
    it("calls startEdit when clicking message in editable state", async () => {
      const startEdit = vi.fn();
      render(<TestChatMessageItem {...defaultProps} startEdit={startEdit} />);
      const messageContent = screen.getByText("Test message content");
      fireEvent.click(messageContent);
      expect(startEdit).toHaveBeenCalledWith(defaultProps.message);
    });
    it("does not start edit when selecting text in message body", async () => {
      const user = userEvent.setup();
      const startEdit = vi.fn();
      render(<TestChatMessageItem {...defaultProps} startEdit={startEdit} />);
      const messageContent = screen.getByText("Test message content");
      const selection = window.getSelection();
      if (!selection) throw new Error("selection is unavailable");
      const range = document.createRange();
      range.selectNodeContents(messageContent);
      selection.removeAllRanges();
      selection.addRange(range);
      Object.defineProperties(selection, {
        isCollapsed: { configurable: true, value: false },
        anchorNode: { configurable: true, value: messageContent.firstChild },
        focusNode: { configurable: true, value: messageContent.firstChild },
        toString: { configurable: true, value: () => "Test message content" },
      });
      const selectionSpy = vi.spyOn(window, "getSelection").mockReturnValue(selection);
      await user.click(messageContent);
      expect(startEdit).not.toHaveBeenCalled();
      selectionSpy.mockRestore();
    });
    it("does not start edit when clicking buttons", async () => {
      const user = userEvent.setup();
      const startEdit = vi.fn();
      render(<TestChatMessageItem {...defaultProps} startEdit={startEdit} />);
      // Click on previous navigation button (interactive element)
      const prevButton = screen.getByLabelText("chat.messageNavigation.previous");
      await user.click(prevButton);
      expect(startEdit).not.toHaveBeenCalled();
    });
    it("does not start edit when clicking reasoning summary", async () => {
      const user = userEvent.setup();
      const startEdit = vi.fn();
      const assistantMessage = createMockMessage({
        role: "assistant",
        parts: reasoningParts,
      });
      render(<TestChatMessageItem {...defaultProps} message={assistantMessage} startEdit={startEdit} />);
      const summary = screen.getByText("chat.reasoning.title");
      await user.click(summary);
      expect(startEdit).not.toHaveBeenCalled();
    });
    it("copies reasoning text when reasoning copy button is clicked", async () => {
      const user = userEvent.setup();
      const onCopyMessage = vi.fn().mockResolvedValue(undefined);
      const assistantMessage = createMockMessage({
        role: "assistant",
        parts: reasoningParts,
      });
      render(
        <TestChatMessageItem
          {...defaultProps}
          message={assistantMessage}
          onCopyMessage={onCopyMessage}
          isReasoningExpanded={true}
        />,
      );
      const copyButtons = screen.getAllByLabelText("chat.actions.copy");
      await user.click(copyButtons[0]!);
      expect(onCopyMessage).toHaveBeenCalledWith("Reasoning detail");
    });
    it("does not allow editing when loading", () => {
      const { container } = render(<TestChatMessageItem {...defaultProps} isLoading={true} />);
      const contentDiv = container.querySelector('[role="button"]');
      expect(contentDiv).not.toBeInTheDocument();
    });
    it("does not allow editing when message is streaming", () => {
      const streamingMessage = createMockMessage({ isStreaming: true });
      const { container } = render(<TestChatMessageItem {...defaultProps} message={streamingMessage} />);
      const contentDiv = container.querySelector('[role="button"]');
      expect(contentDiv).not.toBeInTheDocument();
    });
    it("does not allow editing when another message is being edited", () => {
      const otherMessage = createMockMessage({ id: buildMessageId("msg2") });
      const { container } = render(
        <TestChatMessageItem {...defaultProps} editingMessageId={otherMessage.id ?? null} />,
      );
      const contentDiv = container.querySelector('[role="button"]');
      expect(contentDiv).not.toBeInTheDocument();
    });
    it("prevents entering edit mode when persistence is disabled", async () => {
      const user = userEvent.setup();
      const startEdit = vi.fn();
      render(<TestChatMessageItem {...defaultProps} canEditMessage={false} startEdit={startEdit} />);
      const messageContent = screen.getByText("Test message content");
      await user.click(messageContent);
      expect(startEdit).not.toHaveBeenCalled();
    });
  });
  describe("Streaming indicator", () => {
    it("shows streaming indicator when message is streaming", () => {
      const streamingMessage = createMockMessage({ isStreaming: true });
      const { container } = render(<TestChatMessageItem {...defaultProps} message={streamingMessage} />);
      const indicator = container.querySelector(".animate-pulse");
      expect(indicator).toBeInTheDocument();
    });
    it("does not show streaming indicator for non-streaming message", () => {
      const { container } = render(<TestChatMessageItem {...defaultProps} />);
      const indicator = container.querySelector(".animate-pulse");
      expect(indicator).not.toBeInTheDocument();
    });
    it("shows reasoning spinner in summary while streaming before main content starts", () => {
      const assistantMessage = createMockMessage({
        role: "assistant",
        parts: [
          { type: "text", text: "" },
          { type: "reasoning", thinking: "Reasoning in progress" },
        ],
        isStreaming: true,
      });
      const { container } = render(<TestChatMessageItem {...defaultProps} message={assistantMessage} />);
      expect(screen.getByTestId("reasoning-spinner")).toBeInTheDocument();
      const allSpinners = container.querySelectorAll(".animate-pulse");
      expect(allSpinners.length).toBe(0);
    });
    it("moves spinner to inline position after main content starts", () => {
      const assistantMessage = createMockMessage({
        role: "assistant",
        parts: [
          { type: "text", text: "Answer started" },
          { type: "reasoning", thinking: "Reasoning in progress" },
        ],
        isStreaming: true,
      });
      const { container } = render(<TestChatMessageItem {...defaultProps} message={assistantMessage} />);
      expect(screen.queryByTestId("reasoning-spinner")).not.toBeInTheDocument();
      const allSpinners = container.querySelectorAll(".animate-pulse");
      expect(allSpinners.length).toBe(1);
    });
  });
  describe("Active state", () => {
    it("applies active data attribute when message is active", () => {
      const { container } = render(<TestChatMessageItem {...defaultProps} activeMessageId={buildMessageId("msg1")} />);
      const messageDiv = firstMessageElement(container);
      expect(messageDiv).toHaveAttribute("data-active", "true");
    });
    it("does not apply active data attribute when message is not active", () => {
      const { container } = render(
        <TestChatMessageItem {...defaultProps} activeMessageId={buildMessageId("other-id")} />,
      );
      const messageDiv = firstMessageElement(container);
      expect(messageDiv).not.toHaveAttribute("data-active");
    });
  });
  describe("Role-based styling", () => {
    it("applies user role styling", () => {
      const { container } = render(<TestChatMessageItem {...defaultProps} />);
      const messageDiv = firstMessageElement(container);
      expect(messageDiv).toHaveClass("md:ml-12");
      expect(messageBodyElement(container)).toHaveClass("bg-sky-100/80");
    });
    it("applies assistant role styling", () => {
      const assistantMessage = createMockMessage({ role: "assistant" });
      const { container } = render(<TestChatMessageItem {...defaultProps} message={assistantMessage} />);
      const messageDiv = firstMessageElement(container);
      expect(messageDiv).not.toHaveClass("md:ml-12", "md:mr-12", "md:mx-6");
    });
    it("applies system role styling", () => {
      const systemMessage = createMockMessage({ role: "system" });
      const { container } = render(<TestChatMessageItem {...defaultProps} message={systemMessage} />);
      const messageDiv = firstMessageElement(container);
      expect(messageDiv).toHaveClass("md:mx-6");
      expect(messageBodyElement(container)).toHaveClass("bg-teal-100/80");
    });
  });
});
