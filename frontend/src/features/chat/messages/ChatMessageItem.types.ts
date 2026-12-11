import type { MessageId } from "@/types/semantic-types.gen";

/**
 * Per-message reasoning-section expand/collapse state. The expanded flag and
 * its toggle handler are always read and passed together, from ChatMessageItem
 * down through MessageBody to the reasoning disclosure UI.
 */
export interface MessageReasoningDisplay {
  isExpanded: boolean;
  onExpandedChange: (open: boolean) => void;
}

/**
 * Per-message editability inputs that ChatMessageItem needs to decide whether
 * pointer/keyboard interaction may enter edit mode, and whether the action
 * bar's edit/regenerate affordances stay enabled. Both flags come from the
 * same "can this specific message be edited right now" decision the parent
 * list computes per item.
 */
export interface MessageEditEligibility {
  canEditMessage: boolean;
  isProjectedAssistantEditContinuation: boolean;
  persistedMutationUnavailableReason?: string;
}

/**
 * List-wide identity markers a message item compares against its own
 * message.id to decide its selected/editing look. Both come from the same
 * MessageList selection/editing session and are always read together.
 */
export interface MessageListSelection {
  activeMessageId: MessageId | null;
  editingMessageId: MessageId | null;
}

/**
 * View-local rendering hints a message item receives from the virtualized
 * list: an extra className to merge into the row, and whether this row is
 * the current scroll-to-message jump target. Both are pure presentation,
 * never read by any child below ChatMessageItem.
 */
export interface MessageItemViewHints {
  className?: string;
  isJumpHighlighted?: boolean;
}

export interface MessageSearchHighlight {
  query: string;
  activeMatchStart: number | null;
  isActive: boolean;
}

export interface MessageRemoteUpdateAffordance {
  targetMessageId: MessageId;
  onApply: () => void;
}
