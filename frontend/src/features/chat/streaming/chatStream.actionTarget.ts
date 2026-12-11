import { DURABLE_ACTION_KIND, type DurableActionKind } from "@/types/api/contracts.gen";
import type {
  EditSubmitActionTarget,
  RegenerateActionTarget,
  ResendActionTarget,
  SendActionTarget,
} from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";

type DurableActionTarget = SendActionTarget | EditSubmitActionTarget | ResendActionTarget | RegenerateActionTarget;

export const buildDurableActionTarget = (
  actionKind: DurableActionKind,
  message: Message,
  assistantMessageId: MessageId,
  sourceMessageId?: MessageId | null,
): DurableActionTarget => {
  if (!message.id) throw new Error("durable action requires a user message ID");
  const messageId = message.id;
  const common = { action_kind: actionKind, assistant_message_id: assistantMessageId };
  switch (actionKind) {
    case DURABLE_ACTION_KIND.SEND:
      return { ...common, user_message_id: messageId, parent_message_id: message.parent_chat_message_id };
    case DURABLE_ACTION_KIND.EDIT_SUBMIT:
      if (!sourceMessageId) throw new Error("edit-submit requires a source user message ID");
      return {
        ...common,
        source_user_message_id: sourceMessageId,
        edited_user_message_id: messageId,
        parent_message_id: message.parent_chat_message_id,
      };
    case DURABLE_ACTION_KIND.RESEND:
      if (!sourceMessageId) throw new Error("resend requires a source user message ID");
      return {
        ...common,
        source_user_message_id: sourceMessageId,
        resent_user_message_id: messageId,
        parent_message_id: message.parent_chat_message_id,
      };
    case DURABLE_ACTION_KIND.REGENERATE:
      if (!sourceMessageId) throw new Error("regenerate requires a source assistant message ID");
      return {
        ...common,
        source_assistant_message_id: sourceMessageId,
        parent_user_message_id: messageId,
      };
    case DURABLE_ACTION_KIND.CONTINUE:
      throw new Error("continue uses the dedicated continuation endpoint");
  }
};
