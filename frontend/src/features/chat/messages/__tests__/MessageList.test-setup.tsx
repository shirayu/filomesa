import { screen } from "@testing-library/react";
import type userEvent from "@testing-library/user-event";
import type { ComponentProps, ReactNode } from "react";
import { vi } from "vitest";
import { createTestMessage as createTestMessageUtil } from "@/features/chat/test-utils";
import type { Message } from "@/types/chat";
import type { MessageList } from "../display/MessageList";
import { buildChatTreeFromMessages } from "../tree";

vi.mock("@/lib/datetime", () => ({
  useDateTime: () => ({
    formatDisplay: (value: string) => `formatted-${value}`,
  }),
}));

vi.mock("@/components/ui/scroll-area", () => ({
  ScrollArea: ({ children, className }: { children: ReactNode; className?: string }) => (
    <div data-testid="scroll-area" className={className}>
      {children}
    </div>
  ),
}));

vi.mock("@/components/ui/popover", () => ({
  Popover: ({ children }: { children: ReactNode }) => <div>{children}</div>,
  PopoverTrigger: ({ children }: { children: ReactNode }) => <>{children}</>,
  PopoverContent: ({ children }: { children: ReactNode }) => <div>{children}</div>,
}));

vi.mock("@/components/ui/button", () => ({
  Button: ({
    children,
    variant,
    size,
    loading,
    locked,
    ...props
  }: React.ButtonHTMLAttributes<HTMLButtonElement> & {
    variant?: string;
    size?: string;
    loading?: boolean;
    locked?: boolean;
  }) => (
    <button type="button" {...props}>
      {children}
    </button>
  ),
}));

vi.mock("@/components/ui/textarea", () => ({
  Textarea: (props: ComponentProps<"textarea">) => <textarea {...props} />,
}));

vi.mock("@/components/ui/markdown", () => ({
  Markdown: ({ children }: { children: ReactNode }) => <div data-testid="markdown">{children}</div>,
}));

vi.mock("@/components/ui/dropdown-menu", () => ({
  DropdownMenu: ({ children }: { children: ReactNode }) => <>{children}</>,
  DropdownMenuTrigger: ({ children }: { children: ReactNode }) => <>{children}</>,
  DropdownMenuContent: ({ children }: { children: ReactNode }) => <div>{children}</div>,
  DropdownMenuItem: ({
    children,
    onSelect,
  }: {
    children: ReactNode;
    onSelect?: (event: { preventDefault: () => void }) => void;
  }) => (
    <button
      type="button"
      onClick={() => {
        onSelect?.({ preventDefault: () => undefined });
      }}
    >
      {children}
    </button>
  ),
}));

vi.mock("../details", () => ({
  MessageDetails: () => <span data-testid="message-details" />,
}));

vi.mock("@/features/chat/components/DeleteMessageDialog", () => ({
  DeleteMessageDialog: ({
    open,
    onConfirm,
    isDeleting,
  }: {
    open: boolean;
    onOpenChange: (open: boolean) => void;
    onConfirm: () => void;
    isDeleting?: boolean;
  }) =>
    open ? (
      <div data-testid="delete-message-dialog">
        <button type="button" onClick={onConfirm} disabled={isDeleting} data-testid="confirm-delete-button">
          {isDeleting ? "Deleting..." : "Confirm Delete"}
        </button>
      </div>
    ) : null,
}));

export type MessageListProps = ComponentProps<typeof MessageList>;

type MessageListTestOverrides = Partial<MessageListProps> & {
  projectedAssistantEditContinuationMessageIds?: MessageListProps["activity"]["projectedAssistantEditContinuationMessageIds"];
  beginAssistantEditContinuationProjection?: MessageListProps["controllers"]["itemCommands"]["beginAssistantEditContinuationProjection"];
  clearAssistantEditContinuationProjection?: MessageListProps["controllers"]["itemCommands"]["clearAssistantEditContinuationProjection"];
  isLoading?: MessageListProps["capabilities"]["isLoading"];
  streamingMessageId?: MessageListProps["activity"]["streamingMessageId"];
  canEditMessages?: MessageListProps["capabilities"]["canEditMessages"];
  onCopyMessage?: MessageListProps["controllers"]["itemCommands"]["onCopyMessage"];
  onRegenerate?: MessageListProps["controllers"]["itemCommands"]["onRegenerate"];
  onContinue?: MessageListProps["controllers"]["itemCommands"]["onContinue"];
  onEditMessage?: MessageListProps["controllers"]["itemCommands"]["onEditMessage"];
  onResendUserMessage?: MessageListProps["controllers"]["itemCommands"]["onResendUserMessage"];
  onDeleteMessage?: MessageListProps["controllers"]["viewport"]["onDeleteMessage"];
  onDeleteMessageWithSiblings?: MessageListProps["controllers"]["viewport"]["onDeleteMessageWithSiblings"];
  regeneratingMessageId?: MessageListProps["activity"]["regeneratingMessageId"];
  resendingMessageId?: MessageListProps["activity"]["resendingMessageId"];
  activeMessageId?: MessageListProps["conversation"]["activeMessageId"];
  onSelectMessage?: MessageListProps["controllers"]["viewport"]["onSelectMessage"];
  showGenerationTime?: MessageListProps["capabilities"]["showGenerationTime"];
  keepGenerationTimeAfterCompletion?: MessageListProps["capabilities"]["keepGenerationTimeAfterCompletion"];
  className?: string;
  onScrollReady?: MessageListProps["controllers"]["viewport"]["onScrollReady"];
  onRelativeNavigationReady?: MessageListProps["controllers"]["viewport"]["onRelativeNavigationReady"];
  scrollBoundaryKey?: MessageListProps["conversation"]["scrollBoundaryKey"];
  jumpToMessageId?: MessageListProps["controllers"]["viewport"]["jumpToMessageId"];
  onJumpToMessageHandled?: MessageListProps["controllers"]["viewport"]["onJumpToMessageHandled"];
  onMessageSearchOpenReady?: MessageListProps["controllers"]["viewport"]["onMessageSearchOpenReady"];
  onMessageEditDraftStateChange?: MessageListProps["controllers"]["viewport"]["onMessageEditDraftStateChange"];
};

export const createProps = (messages: Message[], overrides: MessageListTestOverrides = {}): MessageListProps => {
  const chatTree = buildChatTreeFromMessages(messages);

  const lastId = messages.length > 0 ? (messages[messages.length - 1]?.id ?? null) : null;
  const activeMessageId = lastId && lastId.length > 0 ? lastId : null;

  const baseProps: MessageListProps = {
    conversation: {
      messages,
      chatTree,
      activeMessageId: overrides.activeMessageId ?? activeMessageId,
      scrollBoundaryKey: overrides.scrollBoundaryKey,
      ...overrides.conversation,
    },
    activity: {
      projectedAssistantEditContinuationMessageIds: overrides.projectedAssistantEditContinuationMessageIds,
      streamingMessageId: overrides.streamingMessageId ?? null,
      regeneratingMessageId: overrides.regeneratingMessageId ?? null,
      resendingMessageId: overrides.resendingMessageId ?? null,
      ...overrides.activity,
    },
    capabilities: {
      isLoading: overrides.isLoading ?? false,
      canEditMessages: overrides.canEditMessages ?? true,
      showGenerationTime: overrides.showGenerationTime,
      keepGenerationTimeAfterCompletion: overrides.keepGenerationTimeAfterCompletion,
      ...overrides.capabilities,
    },
    controllers: {
      itemCommands: {
        beginAssistantEditContinuationProjection: overrides.beginAssistantEditContinuationProjection,
        clearAssistantEditContinuationProjection: overrides.clearAssistantEditContinuationProjection,
        onCopyMessage: overrides.onCopyMessage ?? vi.fn(),
        onRegenerate: overrides.onRegenerate ?? vi.fn(),
        onContinue: overrides.onContinue,
        onEditMessage: overrides.onEditMessage ?? vi.fn().mockResolvedValue("new-message-id"),
        onResendUserMessage: overrides.onResendUserMessage ?? vi.fn(),
        ...overrides.controllers?.itemCommands,
      },
      viewport: {
        onDeleteMessage: overrides.onDeleteMessage,
        onDeleteMessageWithSiblings: overrides.onDeleteMessageWithSiblings,
        onSelectMessage: overrides.onSelectMessage ?? vi.fn(),
        onScrollReady: overrides.onScrollReady,
        onRelativeNavigationReady: overrides.onRelativeNavigationReady,
        jumpToMessageId: overrides.jumpToMessageId,
        onJumpToMessageHandled: overrides.onJumpToMessageHandled,
        onMessageSearchOpenReady: overrides.onMessageSearchOpenReady,
        onMessageEditDraftStateChange: overrides.onMessageEditDraftStateChange,
        ...overrides.controllers?.viewport,
      },
    },
    view: {
      className: overrides.className,
      ...overrides.view,
    },
  };

  return baseProps;
};

export const clickDeleteAction = async (user: ReturnType<typeof userEvent.setup>, targetIndex = -1) => {
  const actionButtons = screen.getAllByLabelText("common.labels.actions");
  const resolvedIndex = targetIndex >= 0 ? targetIndex : actionButtons.length + targetIndex;
  await user.click(actionButtons[resolvedIndex]);
  const deleteButtons = screen.getAllByText("chat.actions.delete");
  await user.click(deleteButtons[deleteButtons.length - 1]);
};

export const createTestMessage = createTestMessageUtil;
