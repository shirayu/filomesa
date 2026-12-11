import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import { findNodeById, findParentNode } from "@/features/chat/messages/tree";
import { useDateTime } from "@/lib/datetime";
import { MESSAGE_ROLE } from "@/types/api/contracts.gen";
import type { ChatTree, Message } from "@/types/chat";
import { MessageConfigurationAccordion } from "./MessageConfigurationAccordion";
import { MessageContextSelectionDetails } from "./MessageContextSelectionDetails";
import { MessageGenerationMetrics } from "./MessageGenerationMetrics";
import { MessageInfoButton } from "./MessageInfoButton";
import { MessageMetadataTable } from "./MessageMetadataTable";

interface MessageDetailsProps {
  message: Message;
  chatTree?: ChatTree;
}

export const MessageDetails = ({ message, chatTree }: MessageDetailsProps) => {
  const { t } = useTranslation();
  const { formatDisplay } = useDateTime();

  const roleLabel =
    message.role === MESSAGE_ROLE.USER ? t("chat.messageDetails.user") : t("chat.messageDetails.assistant");

  const hierarchyInfo = useMemo(() => {
    if (!chatTree || !message.id) {
      return { siblingCount: 0, childrenCount: 0 };
    }

    const currentNode = findNodeById(chatTree, message.id);
    if (!currentNode) {
      return { siblingCount: 0, childrenCount: 0 };
    }

    let parentNode = null;
    if (message.parent_chat_message_id) {
      parentNode = findParentNode(chatTree, message.id);
    }

    const siblingCount = parentNode ? parentNode.children.length : chatTree.roots.length;
    const childrenCount = currentNode.children.length;

    return { siblingCount, childrenCount };
  }, [chatTree, message.id, message.parent_chat_message_id]);

  const chatParams = message.generation_request?.chat_params ?? null;
  const chatPromptConfig = message.generation_request?.chat_prompt_config ?? null;
  const showConfigurationSection = chatParams !== null || chatPromptConfig !== null;

  return (
    <MessageInfoButton>
      <div className="space-y-2 text-sm">
        <div className="font-medium border-b border-border pb-1 pr-6">{t("chat.messageDetails.title")}</div>
        <MessageMetadataTable
          message={message}
          roleLabel={roleLabel}
          formatDisplay={formatDisplay}
          hierarchyInfo={hierarchyInfo}
        />
        <MessageGenerationMetrics message={message} />
        <MessageContextSelectionDetails message={message} />
        {showConfigurationSection ? (
          <MessageConfigurationAccordion chatParams={chatParams} chatPromptConfig={chatPromptConfig} />
        ) : null}
      </div>
    </MessageInfoButton>
  );
};
