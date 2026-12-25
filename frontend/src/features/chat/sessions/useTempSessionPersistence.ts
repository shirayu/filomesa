import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router";
import { CACHE_KEYS } from "@/constants/cache";
import { ROUTES } from "@/constants/routes.gen";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import { useChatNotificationScope, useOptionalNotificationActions } from "@/hooks/useNotifications";
import type { TempChatSaveResult } from "@/hooks/useTempChatSaveAction";
import type { ChatSessionResponse } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import type { SessionId } from "@/types/semantic-types.gen";
import { applySessionUpdate, type SessionPageUpdateContext } from "./chatSessionQueryCache";
import { chatSessionService } from "./chatSessionService";

const prependSessionToCachedLists = (
  queryClient: ReturnType<typeof useQueryClient>,
  session: ChatSessionResponse,
): void => {
  applySessionUpdate(queryClient, (page, context: SessionPageUpdateContext) => {
    const isFirstPage = context.kind === "infinite" ? context.pageIndex === 0 : context.page === 0;
    if (!isFirstPage) {
      return page;
    }
    const sessions = [session, ...page.sessions.filter((item) => item.id !== session.id)];
    return {
      ...page,
      sessions: sessions.slice(0, page.limit),
    };
  });
};

interface UseTempSessionPersistenceOptions {
  isTempMode: boolean;
  messages: Message[];
  tempTitle: string | null;
  onSessionCreated?: (sessionId: SessionId) => void;
}

interface UseTempSessionPersistenceResult {
  saveTempChat: () => Promise<TempChatSaveResult>;
  isSavingTempChat: boolean;
}

export const useTempSessionPersistence = ({
  isTempMode,
  messages,
  tempTitle,
  onSessionCreated,
}: UseTempSessionPersistenceOptions): UseTempSessionPersistenceResult => {
  const [isSavingTempChat, setIsSavingTempChat] = useState(false);
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const { t } = useTranslation();
  const { handleError, handleSuccess } = useApiErrorHandler("chat");
  const notificationScope = useChatNotificationScope();
  const notificationActions = useOptionalNotificationActions();

  const saveTempChat = useCallback(async (): Promise<TempChatSaveResult> => {
    if (!isTempMode || messages.length === 0 || isSavingTempChat) {
      return { status: "failed" };
    }

    setIsSavingTempChat(true);
    try {
      const sessionTitle = tempTitle?.trim();
      const result = await chatSessionService.saveSession(messages, undefined, sessionTitle || undefined);
      const newSessionId = result?.session?.id;

      if (!newSessionId) {
        throw new Error("Missing session id from save response");
      }

      if (notificationScope !== undefined) {
        notificationActions?.promoteScope(notificationScope, newSessionId);
      }

      prependSessionToCachedLists(queryClient, result.session);
      onSessionCreated?.(newSessionId);
      handleSuccess(t("chat.temp.saveSuccess"));
      await queryClient.invalidateQueries({ queryKey: CACHE_KEYS.CHAT_SESSIONS, refetchType: "none" });
      void navigate(`${ROUTES.CHAT}/${newSessionId}`, { replace: false });
      return { status: "saved", sessionId: newSessionId };
    } catch (error) {
      handleError(error, t("chat.temp.saveFailed"));
      return { status: "failed" };
    } finally {
      setIsSavingTempChat(false);
    }
  }, [
    handleError,
    handleSuccess,
    isSavingTempChat,
    isTempMode,
    messages,
    navigate,
    onSessionCreated,
    queryClient,
    t,
    tempTitle,
    notificationScope,
    notificationActions,
  ]);

  return {
    saveTempChat,
    isSavingTempChat,
  };
};
