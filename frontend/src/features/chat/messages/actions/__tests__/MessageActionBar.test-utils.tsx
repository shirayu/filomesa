import type { ChatTree, Message } from "@/types/chat";
import { MessageActionBar } from "../MessageActionBar";
import type { MessageActionCommands, MessageActivityIds } from "../MessageActionCommands.types";

type TestMessageActionBarProps = MessageActivityIds & {
  message: Message;
  chatTree: ChatTree;
  isLoading: boolean;
  isDisabled?: boolean;
  persistedMutationUnavailableReason?: string;
  onCopy?: MessageActionCommands["onCopyMessage"];
  onRegenerate?: MessageActionCommands["onRegenerate"];
  onContinue?: MessageActionCommands["onContinue"];
  onResend?: MessageActionCommands["onResendUserMessage"];
  onDelete?: MessageActionCommands["onDeleteMessage"];
  onDeleteWithSiblings?: MessageActionCommands["onDeleteMessageWithSiblings"];
  onEdit?: () => void;
};

export const TestMessageActionBar = ({
  onCopy = async () => {},
  onRegenerate,
  onContinue,
  onResend,
  onDelete,
  onDeleteWithSiblings,
  message,
  chatTree,
  isDisabled,
  persistedMutationUnavailableReason,
  streamingMessageId,
  regeneratingMessageId,
  resendingMessageId,
  ...props
}: TestMessageActionBarProps) => (
  <MessageActionBar
    {...props}
    context={{ message, chatTree }}
    availability={{ isDisabled, persistedMutationUnavailableReason }}
    activity={{ streamingMessageId, regeneratingMessageId, resendingMessageId }}
    actions={{
      onCopyMessage: onCopy,
      onRegenerate,
      onContinue,
      onResendUserMessage: onResend,
      onDeleteMessage: onDelete,
      onDeleteMessageWithSiblings: onDeleteWithSiblings,
    }}
  />
);
