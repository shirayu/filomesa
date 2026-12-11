import type { TFunction } from "i18next";
import { useCallback, useRef } from "react";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { resolveActiveBranchMessages } from "@/features/chat/messages/tree";
import type { ChatTree, Message } from "@/types/chat";
import type { MessageId, SessionId } from "@/types/semantic-types.gen";
import { copyToClipboard } from "@/utils/clipboard";

interface UseChatPageActionsParams {
  allMessages: Message[];
  chatTree: ChatTree;
  activeMessageId: MessageId | null;
  exportChat: (
    messages: Message[],
    sessionId: SessionId | null,
    preferredTitle: string | null,
    activeMessageId: MessageId | null,
  ) => Promise<void>;
  currentSessionId?: SessionId;
  tempChatTitle: string | null;
  sessionTitle?: string | null;
  isTempMode: boolean;
  t: TFunction;
  handleSuccess: (message: string) => void;
  handleError: (error: unknown, fallbackMessage: string) => void;
}

export interface ChatPageActionHandlers {
  exportChatHistory: () => Promise<void>;
  copyMessageContent: (content: string) => Promise<void>;
  copyBranchContent: () => Promise<void>;
}

export const useChatPageActions = ({
  allMessages,
  chatTree,
  activeMessageId,
  exportChat,
  currentSessionId,
  tempChatTitle,
  sessionTitle,
  isTempMode,
  t,
  handleSuccess,
  handleError,
}: UseChatPageActionsParams): ChatPageActionHandlers => {
  const exportFailedRetryMessage = t("chat.actions.exportFailedRetry");
  const latestActionsRef = useRef({
    exportChat,
    currentSessionId,
    tempChatTitle,
    sessionTitle,
    isTempMode,
    t,
    exportFailedRetryMessage,
    handleSuccess,
    handleError,
    allMessages,
    chatTree,
    activeMessageId,
  });
  latestActionsRef.current = {
    exportChat,
    currentSessionId,
    tempChatTitle,
    sessionTitle,
    isTempMode,
    t,
    exportFailedRetryMessage,
    handleSuccess,
    handleError,
    allMessages,
    chatTree,
    activeMessageId,
  };

  const exportChatHistory = useCallback(async () => {
    const {
      exportChat: runExport,
      allMessages,
      currentSessionId,
      sessionTitle,
      tempChatTitle,
      activeMessageId,
      exportFailedRetryMessage,
    } = latestActionsRef.current;
    const titleForExport = sessionTitle ?? tempChatTitle;
    try {
      await runExport(allMessages, currentSessionId ?? null, titleForExport ?? null, activeMessageId);
    } catch (error) {
      latestActionsRef.current.handleError(error, exportFailedRetryMessage);
    }
  }, []);

  const copyMessageContent = useCallback(async (content: string) => {
    const { handleSuccess, handleError, t } = latestActionsRef.current;
    try {
      await copyToClipboard(content);
      handleSuccess(t("chat.copied"));
    } catch (error) {
      handleError(error, "Failed to copy message");
    }
  }, []);

  const copyBranchContent = useCallback(async () => {
    const { activeMessageId, chatTree, handleError, handleSuccess, isTempMode, t, tempChatTitle, sessionTitle } =
      latestActionsRef.current;
    try {
      const adjustedSessionTitle = isTempMode ? tempChatTitle || t("chat.actions.newTempChat") : sessionTitle || "";

      const isMarkdownWhitespace = (char: string | undefined): boolean =>
        char === " " || char === "\t" || char === "\n" || char === "\r" || char === "\f" || char === "\v";

      const adjustHeadingLine = (line: string): string => {
        let level = 0;
        while (level < line.length && line[level] === "#") level += 1;
        if (level < 1 || level > 6 || !isMarkdownWhitespace(line[level])) return line;
        const newLevel = Math.min(level + 2, 6);
        return `${"#".repeat(newLevel)} ${line.slice(level + 1)}`;
      };

      const adjustMarkdownHeadings = (content: string): string => content.split("\n").map(adjustHeadingLine).join("\n");

      const branchMessages = resolveActiveBranchMessages(chatTree, activeMessageId);

      const branchContent = branchMessages
        .map((message, index) => {
          const roleName = t(`chat.roles.${message.role}`);
          const messageNumber = index + 1;
          const adjustedContent = adjustMarkdownHeadings(extractDisplayText(message));
          return `## ${messageNumber}: ${roleName}\n\n${adjustedContent}`;
        })
        .join("\n\n");

      const fullContent = adjustedSessionTitle ? `# ${adjustedSessionTitle}\n\n${branchContent}` : branchContent;

      await copyToClipboard(fullContent);
      handleSuccess(t("chat.branchNavigator.copySuccess"));
    } catch (error) {
      handleError(error, "Failed to copy branch content");
    }
  }, []);

  return {
    exportChatHistory,
    copyMessageContent,
    copyBranchContent,
  };
};
