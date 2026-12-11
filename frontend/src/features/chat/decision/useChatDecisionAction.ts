import type { useChatPageState } from "@/features/chat/facade/useChatPageState";
import { isStopBusy } from "@/features/chat/hooks/useChatStreaming.stop";
import { createChatBoundaryKeyForSessionState } from "@/features/chat/shared/chatBoundaryKey";
import type { ChatModelChoice } from "./useChatModelChoice";
import { type DecisionAction, useDecisionAction } from "./useDecisionAction";

type ChatPageState = ReturnType<typeof useChatPageState>;

/** Binds the Decision action to the chat page state; one instance serves both the composer and message cards. */
export const useChatDecisionAction = (state: ChatPageState, choice: ChatModelChoice): DecisionAction => {
  const {
    session: { isTempMode, currentSessionId, mutationUnavailableReason },
    chat: {
      data: { messages, isLoading, isGenerationPending, stopState },
      actions: { saveDecisionPair },
    },
    models: { decisionModels, isLoadingModels, partialErrors, queryError, hasReceivedData },
    helpers: { handleError, t },
  } = state;
  const modelCatalogStatus = isLoadingModels
    ? "loading"
    : (queryError !== null || partialErrors.length > 0) && decisionModels.length === 0
      ? "error"
      : !hasReceivedData
        ? "loading"
        : decisionModels.length === 0
          ? "empty"
          : "ready";
  return useDecisionAction({
    boundaryKey: createChatBoundaryKeyForSessionState({ isTempMode, currentSessionId }),
    isTempMode,
    currentSessionId,
    activeBranchMessages: messages,
    decisionModels,
    modelCatalogStatus,
    modelId: choice.decisionModelId,
    onModelChange: choice.setDecisionModelId,
    isContentLoading: !choice.isContentReady,
    isChatBusy: isLoading || isGenerationPending || isStopBusy(stopState),
    mutationUnavailableReason,
    saveDecisionPair,
    onError: (error) => handleError(error, t("chat.decision.failure")),
  });
};
