import type { BeginAssistantEditContinuationProjectionInput } from "@/features/chat/hooks/useChatState";
import type { ContinueMessageCommand, EditMessageCommand, EditMessageResult } from "@/features/chat/messages/editing";
import type { ChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import type { SessionOpenScrollPosition } from "@/types/api/contracts.gen";
import type { ModelLoadingStreamEvent } from "@/types/api/types.gen";
import type { ChatTree, Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";
import type { MessageRemoteUpdateAffordance } from "../../ChatMessageItem.types";
import type { VisibleMessageRange } from "./useVisibleMessageRange";

type MessageListConversation = {
  messages: Message[];
  chatTree: ChatTree;
  activeMessageId: MessageId | null;
  scrollBoundaryKey?: ChatBoundaryKey;
};

type MessageListActivity = {
  projectedAssistantEditContinuationMessageIds?: ReadonlySet<MessageId>;
  streamingMessageId: MessageId | null;
  modelLoading?: ModelLoadingStreamEvent | null;
  regeneratingMessageId: MessageId | null;
  resendingMessageId: MessageId | null;
};

type MessageListCapabilities = {
  isLoading: boolean;
  canEditMessages: boolean;
  imageAttachDisabled?: boolean;
  audioAttachDisabled?: boolean;
  persistedMutationUnavailableReason?: string;
  sessionOpenScrollPosition?: SessionOpenScrollPosition;
  showGenerationTime?: boolean;
  keepGenerationTimeAfterCompletion?: boolean;
};

type MessageListItemCommands = {
  beginAssistantEditContinuationProjection?: (projection: BeginAssistantEditContinuationProjectionInput) => void;
  clearAssistantEditContinuationProjection?: (operationToken: symbol) => void;
  onCopyMessage: (content: string) => Promise<void>;
  onRegenerate: (messageId: MessageId) => void | Promise<void>;
  onContinue?: (command: ContinueMessageCommand) => void | Promise<void>;
  onEditMessage: (command: EditMessageCommand) => Promise<EditMessageResult>;
  onResendUserMessage?: (messageId: MessageId) => void | Promise<void>;
  onReuseDecisionInput?: (message: Message) => void;
};

/** Relative-jump callbacks exposed by MessageList's identity-aware navigation cursor. */
export type MessageListRelativeNavigation = {
  jumpToPreviousMessage: () => void;
  jumpToNextMessage: () => void;
};

type MessageListViewportController = {
  jumpToMessageId?: MessageId | null;
  onDeleteMessage?: (messageId: MessageId) => Promise<void>;
  onDeleteMessageWithSiblings?: (messageId: MessageId) => Promise<void>;
  onSelectMessage: (messageId: MessageId | null) => void;
  onScrollReady?: (scrollToBottom: () => void) => void;
  /** Mirrors onScrollReady's registration pattern for the relative prev/next navigation cursor. */
  onRelativeNavigationReady?: (navigation: MessageListRelativeNavigation) => void;
  onJumpToMessageHandled?: () => void;
  onJumpToMessage?: (messageId: MessageId) => void;
  onMessageNavigationOpenReady?: (open: (() => void) | null) => void;
  onMessageSearchOpenReady?: (open: (() => void) | null) => void;
  /**
   * Mirrors the scroll owner's follow/pause state upward. Presentation state that must read
   * scroll-follow (the remote presentation safety gate) lives above MessageList, which does
   * not itself hold `isAutoScrollPaused`; this callback is the one bridge, read via ref by the
   * caller rather than a dependency, so it never re-renders MessageList's own tree.
   */
  onFollowStateChange?: (isFollowing: boolean) => void;
  /** Reports whether the inline editor currently owns a draft that canonical apply must preserve. */
  onMessageEditDraftStateChange?: (hasMessageEditDraft: boolean) => void;
  /**
   * Mirrors the main viewport's visible-range snapshot upward for the header's
   * ChatBranchNavigator, which lives outside this component tree. Same "callback bridge"
   * pattern as onFollowStateChange: the caller owns whether this triggers a re-render.
   */
  onVisibleMessageRangeChange?: (range: VisibleMessageRange | null) => void;
};

type MessageListControllers = {
  itemCommands: MessageListItemCommands;
  viewport: MessageListViewportController;
};

type MessageListView = {
  className?: string;
};

type MessageListPresentation = {
  pendingRemoteUpdate?: MessageRemoteUpdateAffordance;
  providerFailure?: {
    summary: string;
    detail: string;
    context?: Record<string, unknown>;
  };
};

export type MessageListProps = {
  conversation: MessageListConversation;
  activity: MessageListActivity;
  capabilities: MessageListCapabilities;
  controllers: MessageListControllers;
  presentation?: MessageListPresentation;
  view?: MessageListView;
};
