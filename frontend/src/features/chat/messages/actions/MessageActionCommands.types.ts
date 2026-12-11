import type { ContinueMessageCommand } from "@/features/chat/messages/editing";
import type { Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";

/**
 * Command callbacks that act on a specific message: copy, regenerate,
 * continue, resend, and delete (with or without siblings). Grouped together
 * because they share the same lifecycle: all are "act on this message"
 * commands issued from message-level UI.
 */
export interface MessageActionCommands {
  onCopyMessage: (content: string) => Promise<void>;
  onRegenerate?: (messageId: MessageId) => void | Promise<void>;
  onContinue?: (command: ContinueMessageCommand) => void | Promise<void>;
  onResendUserMessage?: (messageId: MessageId) => void | Promise<void>;
  /** Opens the captured Decision request for editing; a submission creates a new branch pair. */
  onReuseDecisionInput?: (message: Message) => void;
  onDeleteMessage?: (messageId: MessageId) => Promise<void> | void;
  onDeleteMessageWithSiblings?: (messageId: MessageId) => Promise<void> | void;
}

/**
 * The message IDs currently undergoing a generation-lifecycle activity
 * somewhere in the conversation. Message action UI compares its own message
 * against these IDs to decide whether it is currently in flight.
 */
export interface MessageActivityIds {
  streamingMessageId: MessageId | null;
  regeneratingMessageId: MessageId | null;
  resendingMessageId: MessageId | null;
}
