import type { ChatMessageItemProps } from "./ChatMessageItem.contracts";

const sameShallowRecord = (left: object | undefined, right: object | undefined): boolean => {
  if (left === right) return true;
  if (!left || !right) return false;
  const leftRecord = left as Record<string, unknown>;
  const rightRecord = right as Record<string, unknown>;
  const keys = Object.keys(leftRecord);
  return (
    keys.length === Object.keys(rightRecord).length && keys.every((key) => Object.is(leftRecord[key], rightRecord[key]))
  );
};

export const areChatMessageItemPropsEqual = (previous: ChatMessageItemProps, next: ChatMessageItemProps): boolean => {
  const messageId = previous.item.message.id;
  if (
    previous.item.message !== next.item.message ||
    previous.item.index !== next.item.index ||
    previous.item.isLoading !== next.item.isLoading ||
    previous.branch.chatTree !== next.branch.chatTree ||
    previous.selection.activeMessageId !== next.selection.activeMessageId ||
    previous.selection.editingMessageId !== next.selection.editingMessageId ||
    (previous.streamingMessageId === messageId) !== (next.streamingMessageId === messageId) ||
    (previous.regeneratingMessageId === messageId) !== (next.regeneratingMessageId === messageId) ||
    (previous.resendingMessageId === messageId) !== (next.resendingMessageId === messageId) ||
    previous.branch.onSelectMessage !== next.branch.onSelectMessage ||
    !sameShallowRecord(previous.actions, next.actions) ||
    !sameShallowRecord(previous.editing, next.editing) ||
    !sameShallowRecord(previous.editingActions, next.editingActions)
  ) {
    return false;
  }

  return (
    previous.display.reasoning.isExpanded === next.display.reasoning.isExpanded &&
    sameShallowRecord(previous.display.editEligibility, next.display.editEligibility) &&
    sameShallowRecord(previous.display.view, next.display.view) &&
    sameShallowRecord(previous.display.pendingRemoteUpdate, next.display.pendingRemoteUpdate) &&
    sameShallowRecord(previous.display.search, next.display.search)
  );
};
