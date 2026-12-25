import { useCallback } from "react";
import { useChatModelChoice } from "@/features/chat/decision/useChatModelChoice";
import { createChatBoundaryKeyForSessionState } from "@/features/chat/shared/chatBoundaryKey";
import { useTempChatReset } from "@/hooks/useTempChatReset";
import { buildChatUrl } from "@/lib/chatUrl";
import type { useChatPageHandlers } from "./useChatPageHandlers";
import type { useChatPageState } from "./useChatPageState";
import { CHAT_SESSION_PRESENTATION_STATUS } from "./useChatSessionLifecycle.presentationStatus";

/** Binds the page-level chat/Decision model choice to the chat page state and its navigation. */
export const useChatPageModelChoice = (
  state: ReturnType<typeof useChatPageState>,
  handlers: ReturnType<typeof useChatPageHandlers>,
) => {
  const { triggerReset } = useTempChatReset();
  const {
    models: { sortedModels, sortedDecisionModels, selectedModel },
    session: { currentSessionId, isTempMode },
    chat: {
      data: { allMessages, messages },
    },
    meta: { presentationStatus },
    helpers: { navigate },
  } = state;
  // A kind change on content moves to a new conversation: a temporary chat resets in place, a saved chat is left.
  const moveToNewConversation = useCallback(() => {
    if (isTempMode) {
      triggerReset();
      return;
    }
    void navigate(buildChatUrl());
  }, [isTempMode, navigate, triggerReset]);
  return useChatModelChoice({
    boundaryKey: createChatBoundaryKeyForSessionState({ isTempMode, currentSessionId }),
    isTempMode,
    allMessages,
    branchMessages: messages,
    contentReady: presentationStatus === CHAT_SESSION_PRESENTATION_STATUS.ready,
    chatModels: sortedModels,
    decisionModels: sortedDecisionModels,
    selectedChatModel: selectedModel,
    selectChatModel: handlers.handleModelSelection,
    moveToNewConversation,
  });
};
