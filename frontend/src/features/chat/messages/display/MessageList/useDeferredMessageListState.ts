import { useDeferredValue } from "react";
import type { ChatTree, Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";

export const useDeferredMessageListState = ({
  messages,
  chatTree,
  activeMessageId,
}: {
  messages: Message[];
  chatTree: ChatTree;
  activeMessageId: MessageId | null;
}) => {
  const deferredMessagesRaw = useDeferredValue(messages);
  const deferredChatTreeRaw = useDeferredValue(chatTree);
  const deferredActiveMessageIdRaw = useDeferredValue(activeMessageId);
  const isDeferred = deferredMessagesRaw === messages && deferredChatTreeRaw === chatTree;

  return {
    deferredMessages: isDeferred ? deferredMessagesRaw : messages,
    deferredChatTree: isDeferred ? deferredChatTreeRaw : chatTree,
    deferredActiveMessageId: isDeferred ? deferredActiveMessageIdRaw : activeMessageId,
  };
};
