import { type MutableRefObject, useCallback, useEffect } from "react";
import { useTranslation } from "react-i18next";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import type { Message } from "@/types/chat";
import type { SessionId } from "@/types/semantic-types.gen";
import { deriveDecisionTitle } from "../services/decisionTitle";
import { useUpdateChatSessionTitle } from "../sessions/useChatSessionQueries";
import { canTriggerSavedSession, type SavedSessionGuards } from "./useAutoChatTitleGeneration.saved";

interface DecisionTitleTriggerArgs {
  messages: Message[];
  isLoading: boolean;
  isTempMode: boolean;
  sessionId?: SessionId;
  sessionTitle?: string | null;
  tempTitle: string | null;
  setTempTitle: (title: string | null) => void;
  hasGeneratedSavedRef: MutableRefObject<boolean>;
  hasGeneratedTempRef: MutableRefObject<boolean>;
}

/**
 * Deterministic Decision titles. No title-model validation, lease or inference happens, and the chat
 * auto-title setting does not apply. A saved update targets the session id of the call, not the current page.
 *
 * The Decision save path does not go through chat auto-save, so nothing else calls the title triggers for it:
 * the effects below title the open session once its Decision messages are persisted in it, and a temporary
 * chat once it holds a Decision input.
 */
export const useDecisionTitleTriggers = ({
  messages,
  isLoading,
  isTempMode,
  sessionId,
  sessionTitle,
  tempTitle,
  setTempTitle,
  hasGeneratedSavedRef,
  hasGeneratedTempRef,
}: DecisionTitleTriggerArgs) => {
  const { t } = useTranslation();
  const { handleError } = useApiErrorHandler("chat");
  const { mutateAsync: updateTitle } = useUpdateChatSessionTitle();

  const triggerSavedDecisionTitle = useCallback(
    async (targetSessionId: SessionId | null | undefined, requestMessages: Message[], decisionTitle: string) => {
      const guards: SavedSessionGuards = {
        targetSessionId,
        isEnabled: true,
        hasModel: true,
        isLoading,
        hasSufficientMessages: !requestMessages.some((message) => message.isStreaming),
        hasGenerated: hasGeneratedSavedRef.current,
        hasExistingTitle: Boolean(sessionTitle),
      };
      // A blocked trigger is retried by the effect below once loading ends, so no pending intent is kept.
      if (!targetSessionId || !canTriggerSavedSession(guards)) return;
      hasGeneratedSavedRef.current = true;
      try {
        await updateTitle({ sessionId: targetSessionId, title: decisionTitle });
      } catch (error) {
        handleError(error, t("chat.sessions.titleGenerateError"), undefined, "client-coded");
      }
    },
    [handleError, hasGeneratedSavedRef, isLoading, sessionTitle, t, updateTitle],
  );

  const applyTempDecisionTitle = useCallback(
    (decisionTitle: string) => {
      const isReady =
        isTempMode &&
        !tempTitle &&
        !isLoading &&
        !hasGeneratedTempRef.current &&
        !messages.some((message) => message.isStreaming);
      if (!isReady) return;
      hasGeneratedTempRef.current = true;
      setTempTitle(decisionTitle);
    },
    [hasGeneratedTempRef, isLoading, isTempMode, messages, setTempTitle, tempTitle],
  );

  // Only messages already persisted in the open session count: local unsaved messages have no session_id and
  // messages of a previously open session carry that session's id, so neither can title this one.
  useEffect(() => {
    if (isTempMode || !sessionId || sessionTitle) return;
    const decisionTitle = deriveDecisionTitle(messages.filter((message) => message.session_id === sessionId));
    if (decisionTitle === null) return;
    void triggerSavedDecisionTitle(sessionId, messages, decisionTitle);
  }, [isTempMode, messages, sessionId, sessionTitle, triggerSavedDecisionTitle]);

  useEffect(() => {
    if (!isTempMode) return;
    const decisionTitle = deriveDecisionTitle(messages);
    if (decisionTitle !== null) applyTempDecisionTitle(decisionTitle);
  }, [applyTempDecisionTitle, isTempMode, messages]);

  return { triggerSavedDecisionTitle, applyTempDecisionTitle };
};
