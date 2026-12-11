import { useTranslation } from "react-i18next";
import type { ChatTree, Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";
import { OutlineEntryList } from "./OutlineEntryList";

interface OutlinePanelProps {
  messages: Message[];
  chatTree: ChatTree;
  activeMessageId: MessageId | null;
  onJumpToMessage: (messageId: MessageId) => void;
}

export const OutlinePanel = ({ messages, chatTree, activeMessageId, onJumpToMessage }: OutlinePanelProps) => {
  const { t } = useTranslation();
  return (
    <OutlineEntryList
      messages={messages}
      chatTree={chatTree}
      activeMessageId={activeMessageId}
      onJumpToMessage={onJumpToMessage}
      listAttribute="outline-panel-list"
      emptyLabel={t("chat.parameters.outline.empty")}
    />
  );
};
