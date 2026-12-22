import { fireEvent, render, screen } from "@testing-library/react";
import { createRef } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createTestMessage } from "@/features/chat/test-utils";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import type { ChatTree, Message } from "@/types/chat";
import { mockChatMessageItemDependencies } from "./__tests__/fixtures/chatMessageItemMocks";
import { type ChatMessageItemFixtureProps, toChatMessageItemProps } from "./__tests__/fixtures/chatMessageItemProps";
import { resetBranchNavigationFocusHandoff } from "./branch/branchNavigationFocusHandoff";
import { ChatMessageItem } from "./ChatMessageItem";

mockChatMessageItemDependencies();

const createMockMessage = (overrides?: Partial<Message>): Message => {
  const defaults = {
    id: "msg1",
    role: "user" as const,
    parts: [{ type: "text", text: "Test message content" }],
    created_at: "2025-01-01T00:00:00Z",
    isStreaming: false,
  };
  const merged = { ...defaults, ...overrides };
  const testMessage = createTestMessage({
    id: merged.id ?? "msg1",
    role: merged.role,
    text: "Test message content",
    created_at: merged.created_at ?? undefined,
  });
  return { ...testMessage, ...overrides };
};

const createMockChatTree = (): ChatTree => ({
  roots: [],
  nodeMap: new Map(),
});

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

describe("ChatMessageItem branch navigation", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    resetBranchNavigationFocusHandoff();
  });

  it("keeps focus on the next button after the branch switch remounts the message", () => {
    const first = createMockMessage({ id: buildMessageId("msg1") });
    const second = createMockMessage({ id: buildMessageId("msg2") });
    const { rerender } = render(<TestChatMessageItem {...defaultProps} key="msg1" message={first} />);

    fireEvent.click(screen.getByLabelText("chat.messageNavigation.next"));
    // The viewport remounts on a branch switch, so the pressed button is replaced.
    rerender(<TestChatMessageItem {...defaultProps} key="msg2" message={second} />);

    expect(screen.getByLabelText("chat.messageNavigation.next")).toHaveFocus();
  });

  it("falls back to the other direction when the target button is disabled after the switch", () => {
    const second = createMockMessage({ id: buildMessageId("msg2") });
    const last = createMockMessage({ id: buildMessageId("msg3") });
    const { rerender } = render(<TestChatMessageItem {...defaultProps} key="msg2" message={second} />);

    fireEvent.click(screen.getByLabelText("chat.messageNavigation.next"));
    rerender(<TestChatMessageItem {...defaultProps} key="msg3" message={last} />);

    expect(screen.getByLabelText("chat.messageNavigation.previous")).toHaveFocus();
  });

  it("does not steal focus when no branch navigation was requested", () => {
    render(<TestChatMessageItem {...defaultProps} />);

    expect(screen.getByLabelText("chat.messageNavigation.next")).not.toHaveFocus();
  });

  it("renders the current sibling position between navigation buttons", () => {
    const message = createMockMessage({ id: buildMessageId("msg2") });
    render(<TestChatMessageItem {...defaultProps} message={message} />);

    const indicator = screen.getByRole("status", { name: "chat.messageNavigation.position" });
    expect(indicator).toHaveTextContent("2/3");
    const previousButton = screen.getByLabelText("chat.messageNavigation.previous");
    const nextButton = screen.getByLabelText("chat.messageNavigation.next");
    expect(previousButton.compareDocumentPosition(indicator) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(indicator.compareDocumentPosition(nextButton) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("matches first sibling position with previous disabled state", () => {
    render(<TestChatMessageItem {...defaultProps} />);

    expect(screen.getByRole("status", { name: "chat.messageNavigation.position" })).toHaveTextContent("1/3");
    expect(screen.getByLabelText("chat.messageNavigation.previous")).toBeDisabled();
    expect(screen.getByLabelText("chat.messageNavigation.next")).toBeEnabled();
  });

  it("matches last sibling position with next disabled state", () => {
    const message = createMockMessage({ id: buildMessageId("msg3") });
    render(<TestChatMessageItem {...defaultProps} message={message} />);

    expect(screen.getByRole("status", { name: "chat.messageNavigation.position" })).toHaveTextContent("3/3");
    expect(screen.getByLabelText("chat.messageNavigation.previous")).toBeEnabled();
    expect(screen.getByLabelText("chat.messageNavigation.next")).toBeDisabled();
  });

  it("does not render the sibling position when the current message is missing from siblings", () => {
    const message = createMockMessage({ id: buildMessageId("missing-message") });
    render(<TestChatMessageItem {...defaultProps} message={message} />);

    expect(screen.queryByRole("status", { name: "chat.messageNavigation.position" })).not.toBeInTheDocument();
  });

  it("renders the pending sibling update beside branch navigation only for the target message", () => {
    const onApply = vi.fn();
    const message = createMockMessage({ id: buildMessageId("msg2") });
    render(
      <TestChatMessageItem
        {...defaultProps}
        message={message}
        pendingRemoteUpdate={{ targetMessageId: buildMessageId("msg2"), onApply }}
      />,
    );

    const nextButton = screen.getByLabelText("chat.messageNavigation.next");
    const updateButton = screen.getByRole("button", { name: "chat.remoteChange.siblingApply" });
    expect(nextButton.compareDocumentPosition(updateButton) & Node.DOCUMENT_POSITION_PRECEDING).toBeTruthy();

    fireEvent.click(updateButton);
    expect(onApply).toHaveBeenCalledTimes(1);
  });

  it("does not render the pending sibling update on a non-target message", () => {
    render(
      <TestChatMessageItem
        {...defaultProps}
        pendingRemoteUpdate={{ targetMessageId: buildMessageId("msg2"), onApply: vi.fn() }}
      />,
    );

    expect(screen.queryByRole("button", { name: "chat.remoteChange.siblingApply" })).not.toBeInTheDocument();
  });
});
