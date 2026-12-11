import { useMemo } from "react";
import { MESSAGE_ROLE } from "@/types/api/contracts.gen";
import type { Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";
import { findGenerationProgressMessage } from "./MessageList.helpers";

type UseMessageListStreamingStateOptions = {
  deferredMessages: Message[];
  streamingMessageId: MessageId | string | null;
  showGenerationTime: boolean;
  keepGenerationTimeAfterCompletion: boolean;
};

/** Derives the streaming row index and the generation-progress message shown in the viewport overlay. */
export const useMessageListStreamingState = ({
  deferredMessages,
  streamingMessageId,
  showGenerationTime,
  keepGenerationTimeAfterCompletion,
}: UseMessageListStreamingStateOptions) => {
  const streamingMessage = useMemo(
    () =>
      deferredMessages.find((message) => message.id === streamingMessageId) ??
      deferredMessages.find((message) => message.isStreaming) ??
      null,
    [deferredMessages, streamingMessageId],
  );
  const streamingItemIndex = useMemo(() => {
    if (streamingMessage?.role !== MESSAGE_ROLE.ASSISTANT) return -1;
    return deferredMessages.findIndex((m) => m.id === streamingMessage.id);
  }, [deferredMessages, streamingMessage]);
  const generationProgressMessage = useMemo(
    () =>
      findGenerationProgressMessage(
        deferredMessages,
        streamingMessage,
        showGenerationTime,
        keepGenerationTimeAfterCompletion,
      ),
    [deferredMessages, streamingMessage, showGenerationTime, keepGenerationTimeAfterCompletion],
  );
  return { streamingItemIndex, generationProgressMessage };
};
