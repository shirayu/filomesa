import { memo } from "react";
import type { ChatTree, Message } from "@/types/chat";
import { MessageActionButtons } from "./MessageActionButtons";
import type { MessageActionCommands, MessageActivityIds } from "./MessageActionCommands.types";
import { MessageActionLayout } from "./MessageActionLayout";
import { MessageActionMenu } from "./MessageActionMenu";

export type MessageActionAvailability = {
  isDisabled?: boolean;
  persistedMutationUnavailableReason?: string;
};

export type MessageActionBarContext = {
  message: Message;
  chatTree: ChatTree;
};

export type MessageActionBarProps = {
  context: MessageActionBarContext;
  isLoading: boolean;
  activity: MessageActivityIds;
  availability?: MessageActionAvailability;
  actions: MessageActionCommands;
  onEdit?: () => void;
  onMenuOpenChange?: (open: boolean) => void;
};

/**
 * Container that composes inline action buttons and the overflow menu.
 */
export const MessageActionBar = memo(
  ({ context, isLoading, activity, availability, actions, onEdit, onMenuOpenChange }: MessageActionBarProps) => {
    const { message } = context;
    const { isDisabled = false, persistedMutationUnavailableReason } = availability ?? {};
    return (
      <MessageActionLayout>
        <MessageActionButtons
          message={message}
          isLoading={isLoading}
          streamingMessageId={activity.streamingMessageId}
          regeneratingMessageId={activity.regeneratingMessageId}
          resendingMessageId={activity.resendingMessageId}
          isDisabled={isDisabled}
          persistedMutationUnavailableReason={persistedMutationUnavailableReason}
          actions={actions}
        />
        <MessageActionMenu
          context={context}
          isLoading={isLoading}
          activity={activity}
          availability={availability ?? {}}
          actions={actions}
          onEdit={onEdit}
          onOpenChange={onMenuOpenChange}
        />
      </MessageActionLayout>
    );
  },
);
MessageActionBar.displayName = "MessageActionBar";
