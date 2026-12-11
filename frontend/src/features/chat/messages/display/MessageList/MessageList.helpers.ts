import { MESSAGE_ROLE } from "@/types/api/contracts.gen";
import type { Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";

export const toggleReasoningExpanded = (
  current: Record<MessageId, boolean>,
  key: MessageId,
  open: boolean,
): Record<MessageId, boolean> => {
  if (open) {
    if (current[key]) return current;
    return { ...current, [key]: true };
  }

  if (!(key in current)) return current;
  const next = { ...current };
  delete next[key];
  return next;
};

export const findGenerationProgressMessage = (
  deferredMessages: Message[],
  streamingMessage: Message | null,
  showGenerationTime: boolean,
  keepGenerationTimeAfterCompletion: boolean,
): Message | null => {
  if (!showGenerationTime) {
    return null;
  }
  if (streamingMessage?.role === MESSAGE_ROLE.ASSISTANT) {
    return streamingMessage;
  }
  if (!keepGenerationTimeAfterCompletion) {
    return null;
  }
  for (let index = deferredMessages.length - 1; index >= 0; index -= 1) {
    const message = deferredMessages[index];
    if (
      message?.role === MESSAGE_ROLE.ASSISTANT &&
      (message.generation_telemetry?.time_to_first_token_ms !== undefined ||
        message.generation_telemetry?.started_at !== undefined ||
        message.generation_telemetry?.completed_at !== undefined)
    ) {
      return message;
    }
  }
  return null;
};
