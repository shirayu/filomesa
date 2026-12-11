// *.contracts.ts: props types and resolve*Contracts functions for the sibling component (not a compatibility layer).

import type { MessageActionCommands, MessageActivityIds } from "@/features/chat/messages/actions";
import type { ChatTree, Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";
import type {
  MessageEditEligibility,
  MessageItemViewHints,
  MessageListSelection,
  MessageReasoningDisplay,
  MessageRemoteUpdateAffordance,
  MessageSearchHighlight,
} from "./ChatMessageItem.types";
import type { MessageEditingActions, MessageEditingState } from "./hooks/useMessageEditing.types";

export type ChatMessageItemRender = {
  message: Message;
  index: number;
  isLoading: boolean;
};

export type ChatMessageItemBranch = {
  chatTree: ChatTree;
  onSelectMessage: (messageId: MessageId | null) => void;
};

export type ChatMessageItemDisplay = {
  reasoning: MessageReasoningDisplay;
  editEligibility: MessageEditEligibility;
  view?: MessageItemViewHints;
  pendingRemoteUpdate?: MessageRemoteUpdateAffordance;
  search?: MessageSearchHighlight;
};

export type ChatMessageItemProps = MessageActivityIds & {
  item: ChatMessageItemRender;
  branch: ChatMessageItemBranch;
  selection: MessageListSelection;
  actions: MessageActionCommands;
  editing: MessageEditingState;
  editingActions: MessageEditingActions;
  display: ChatMessageItemDisplay;
};

export function resolveChatMessageItemContracts({
  selection,
  actions,
  editing,
  editingActions,
  display,
}: ChatMessageItemProps) {
  const { reasoning, editEligibility, view = {}, pendingRemoteUpdate, search } = display;
  const { className: groupedClassName, isJumpHighlighted: groupedIsJumpHighlighted = false } = view;

  return {
    resolvedSelection: selection,
    resolvedReasoning: reasoning,
    resolvedEditEligibility: editEligibility,
    resolvedActions: actions,
    resolvedEditing: editing,
    resolvedEditingActions: editingActions,
    resolvedClassName: groupedClassName,
    resolvedIsJumpHighlighted: groupedIsJumpHighlighted,
    resolvedPendingRemoteUpdate: pendingRemoteUpdate,
    resolvedSearch: search,
  };
}
