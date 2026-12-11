import { memo, useState } from "react";
import {
  findDecisionInput,
  isDecisionMessage,
  resolveMessageActionsForDecision,
} from "@/features/chat/decision/decisionMessagePolicy";
import { useBranchNavigation } from "@/features/chat/messages/hooks";
import { getMessagePosition } from "@/features/chat/messages/navigation/messageNavigation";
import { cn } from "@/lib/utils";
import { type ChatMessageItemProps, resolveChatMessageItemContracts } from "./ChatMessageItem.contracts";
import { areChatMessageItemPropsEqual } from "./ChatMessageItem.memo";
import { MessageBody } from "./components/MessageBody";
import { MessageHeader } from "./components/MessageHeader";
import { getCanEnterEditMode, getRoleMessageMargin, normalizeId } from "./components/messageItemUtils";

/**
 * Individual message item component.
 * Displays a single message with editing, actions, and branch navigation.
 */
function ChatMessageItemImpl(props: ChatMessageItemProps) {
  const {
    item: { message, index, isLoading },
    branch: { chatTree, onSelectMessage },
    streamingMessageId,
    regeneratingMessageId,
    resendingMessageId,
  } = props;
  const {
    resolvedSelection,
    resolvedReasoning,
    resolvedEditEligibility,
    resolvedActions,
    resolvedEditing,
    resolvedEditingActions,
    resolvedClassName,
    resolvedIsJumpHighlighted,
    resolvedPendingRemoteUpdate,
    resolvedSearch,
  } = resolveChatMessageItemContracts(props);
  const { activeMessageId, editingMessageId } = resolvedSelection;
  const { canEditMessage, isProjectedAssistantEditContinuation, persistedMutationUnavailableReason } =
    resolvedEditEligibility;
  const messageId = normalizeId(message.id);
  const isActive = messageId !== null && activeMessageId === messageId;
  const [isMenuOpen, setIsMenuOpen] = useState(false);

  const { sortedSiblings, currentIndex, siblingPosition, selectBranch } = useBranchNavigation({
    messageId,
    chatTree,
    onSelectMessage,
  });

  const previousSiblingNode = currentIndex > 0 ? sortedSiblings[currentIndex - 1] : null;
  const nextSiblingNode =
    currentIndex >= 0 && currentIndex < sortedSiblings.length - 1 ? sortedSiblings[currentIndex + 1] : null;

  const isEditing = editingMessageId === message.id;
  const isDecision = isDecisionMessage(message);
  const messageActions = resolveMessageActionsForDecision(message, resolvedActions);
  const parentMessage = message.parent_chat_message_id
    ? chatTree.nodeMap.get(message.parent_chat_message_id)?.message
    : undefined;
  const pairedDecisionInput = parentMessage ? findDecisionInput(parentMessage) : undefined;
  const canEnterEditMode = getCanEnterEditMode({
    canEditMessage: canEditMessage && !isDecision,
    isProjectedAssistantEditContinuation,
    isEditing,
    hasEditingMessage: editingMessageId !== null,
    isLoading,
    isStreaming: message.isStreaming,
    isStreamingCurrentMessage: streamingMessageId === message.id,
    hasMessageId: Boolean(message.id),
    isSavingEdit: resolvedEditing.isSavingEdit,
  });

  return (
    <div
      key={messageId ?? `message-${index}`}
      data-message-id={messageId ?? undefined}
      data-contextual-owner
      data-contextual-open={isMenuOpen ? "true" : undefined}
      className={cn(
        "relative flex flex-col px-2 py-1 md:px-3 min-w-0",
        getRoleMessageMargin(message.role),
        resolvedIsJumpHighlighted && "animate-jump-highlight",
        resolvedSearch?.isActive && "ring-2 ring-primary/70 ring-offset-2",
        resolvedClassName,
      )}
      data-active={isActive ? "true" : undefined}
    >
      <div className="order-1 min-w-0 md:order-none">
        <MessageHeader
          item={{ message, position: getMessagePosition(index) }}
          chatTree={chatTree}
          branchNavigation={{ previousSiblingNode, nextSiblingNode, siblingPosition, onSelectNode: selectBranch }}
          pendingRemoteUpdate={resolvedPendingRemoteUpdate}
          onSelectMessage={onSelectMessage}
          actionBar={{
            isLoading,
            activity: { streamingMessageId, regeneratingMessageId, resendingMessageId },
            availability: {
              isDisabled: isProjectedAssistantEditContinuation,
              persistedMutationUnavailableReason,
            },
            actions: messageActions,
            onMenuOpenChange: setIsMenuOpen,
          }}
          onStartEdit={isDecision ? undefined : resolvedEditingActions.startEdit}
        />
      </div>
      <MessageBody
        message={message}
        isEditing={isEditing}
        interaction={{
          canEnterEditMode,
          isGenerationBusy: isLoading || Boolean(message.isStreaming) || streamingMessageId === message.id,
          persistedMutationUnavailableReason,
          search: resolvedSearch,
          pairedDecisionInput,
        }}
        reasoning={resolvedReasoning}
        editing={resolvedEditing}
        editingActions={resolvedEditingActions}
        actions={messageActions}
      />
    </div>
  );
}

export const ChatMessageItem = memo(ChatMessageItemImpl, areChatMessageItemPropsEqual);
ChatMessageItem.displayName = "ChatMessageItem";
