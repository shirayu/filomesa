import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import { deriveContextUsageDisplay } from "@/features/chat/components/contextUsage";
import type { ChatComposerSectionProps } from "@/features/chat/components/pageSections/ChatLayoutSection";
import { COMPOSER_KIND } from "@/features/chat/decision/chatModelChoice";
import type { ChatModelChoice } from "@/features/chat/decision/useChatModelChoice";
import type { DecisionAction } from "@/features/chat/decision/useDecisionAction";
import type { useChatPageHandlers } from "@/features/chat/facade/useChatPageHandlers";
import type { useChatPageState } from "@/features/chat/facade/useChatPageState";
import { isStopBusy } from "@/features/chat/hooks/useChatStreaming.stop";
import { useChatParameterPinning } from "@/features/chat/parameters/generation/useChatParameterPinning";
import { createChatBoundaryKeyForSessionState } from "@/features/chat/shared/chatBoundaryKey";
import { useOptionalAuth } from "@/hooks/auth/useAuth";

type ChatPageState = ReturnType<typeof useChatPageState>;
type ChatPageHandlers = ReturnType<typeof useChatPageHandlers>;

type UseChatComposerPropsParams = {
  state: ChatPageState;
  handlers: Pick<ChatPageHandlers, "handleSendMessage" | "handleRoleChange" | "handleCancelSendPreparation">;
  decision?: DecisionAction;
  choice?: ChatModelChoice;
};

export const useChatComposerProps = ({
  state,
  handlers,
  decision,
  choice,
}: UseChatComposerPropsParams): ChatComposerSectionProps => {
  const {
    ui: { textareaRef, selectedRole },
    chat: {
      // `messages` is the active branch; `allMessages` is the export-scoped conversation
      // dataset. Context usage must evaluate only the active branch, never the export set.
      data: {
        isLoading: streamIsLoading,
        isGenerationPending,
        stopState,
        allMessages,
        messages: activeBranchMessages,
        generationFinalizedVersion,
      },
      actions: { stopMessage },
    },
    io: { handleImportFromFile, handleImportFromData, isImporting },
    session: { isTempMode, currentSessionId, mutationUnavailableReason, recoveryStatus },
    models: { availableModels, selectedModel },
    params: {
      reasoningEffortSelection,
      setReasoningEffortDefault,
      generationParameters,
      structuredOutput,
      workflowControls,
    },
    meta: { setting, pendingRemotePresentation },
    helpers: { handleError },
  } = state;

  const { handleSendMessage, handleRoleChange, handleCancelSendPreparation } = handlers;
  const { t } = useTranslation();
  const { user } = useOptionalAuth();
  const {
    pinnedKeys,
    historyRangePinned,
    isSaving: isPinSaving,
    togglePin,
    toggleHistoryRangePin,
  } = useChatParameterPinning(
    setting.settings.chat.chat_parameter_view?.pinned_parameters ?? [],
    (error) => handleError(error, t("chat.parameters.generation.pinSaveFailed")),
    setting.settings.chat.chat_parameter_view?.history_range_pinned ?? false,
  );

  const currentModel = availableModels.find((m) => m.id === selectedModel);
  const isDecisionComposer = choice?.kind === COMPOSER_KIND.DECISION;
  // Decision inputs are images only; audio is refused at admission and unsupported images are blocked before a run.
  const imageAttachDisabled =
    !isDecisionComposer && (currentModel ? currentModel.capabilities?.image_input === "unsupported" : false);
  const audioAttachDisabled =
    isDecisionComposer || (currentModel ? currentModel.capabilities?.audio_input === "unsupported" : false);
  // A stop/finalize request in flight (including a failed one, so the user can retry
  // via Stop) must keep Send hidden even if the underlying stream fetch already
  // closed; see docs/frontend/architecture/chat/streaming.md.
  const isLoading = streamIsLoading || isStopBusy(stopState);

  // generationFinalizedVersion is an explicit recompute trigger for stream completion, since
  // the active-branch message array can be mutated in place while streaming.
  // biome-ignore lint/correctness/useExhaustiveDependencies: see comment above
  const contextUsage = useMemo(
    () =>
      deriveContextUsageDisplay({
        activeBranchMessages,
        selectedModel,
        currentModel,
        isGenerationPending,
      }),
    // biome-ignore lint/nursery/useReactCompiler: generationFinalizedVersion is an intentional recompute trigger (see above)
    [activeBranchMessages, selectedModel, currentModel, isGenerationPending, generationFinalizedVersion],
  );

  return useMemo(
    () => ({
      identity: {
        userId: user?.id ?? null,
        chatBoundaryKey: createChatBoundaryKeyForSessionState({ isTempMode, currentSessionId }),
      },
      conversation: {
        messages: allMessages,
        contextUsage,
      },
      authoring: {
        selectedRole,
        isLoading,
        isPreparing: isGenerationPending && !streamIsLoading,
        isTempMode,
        imageAttachDisabled,
        audioAttachDisabled,
        persistedMutationUnavailableReason: mutationUnavailableReason,
        recoveryStatus: recoveryStatus && !pendingRemotePresentation.pendingSnapshot ? recoveryStatus : null,
        onRoleChange: handleRoleChange,
        reasoningEffort: reasoningEffortSelection.override,
        reasoningEffortDefault: setting.settings.chat.reasoning_effort_default ?? null,
        reasoningSupport: currentModel?.capabilities?.reasoning,
        reasoningEfforts: currentModel?.capabilities?.reasoning_efforts,
        selectedModel,
        onReasoningEffortChange: reasoningEffortSelection.setOverride,
        onReasoningEffortDefaultChange: setReasoningEffortDefault,
        generationParameters,
        structuredOutput,
        pinnedParameterKeys: pinnedKeys,
        historyRangePinned,
        isPinSaving,
        onToggleParameterPin: togglePin,
        onToggleHistoryRangePin: toggleHistoryRangePin,
        workflowControls: workflowControls ? { ...workflowControls, selectedModel: selectedModel ?? null } : undefined,
      },
      commands: {
        onSendMessage: handleSendMessage,
        onCancelSendPreparation: handleCancelSendPreparation,
        onStopMessage: stopMessage,
      },
      transfer: {
        onImport: handleImportFromFile,
        onImportData: handleImportFromData,
        isImporting,
      },
      view: {
        textareaRef,
      },
      decision: isDecisionComposer ? decision : undefined,
    }),
    [
      textareaRef,
      handleSendMessage,
      handleCancelSendPreparation,
      stopMessage,
      handleImportFromFile,
      handleImportFromData,
      isImporting,
      isLoading,
      isGenerationPending,
      streamIsLoading,
      allMessages,
      contextUsage,
      selectedRole,
      handleRoleChange,
      isTempMode,
      imageAttachDisabled,
      audioAttachDisabled,
      mutationUnavailableReason,
      recoveryStatus,
      pendingRemotePresentation.pendingSnapshot,
      reasoningEffortSelection,
      setting,
      setReasoningEffortDefault,
      currentModel,
      selectedModel,
      generationParameters,
      structuredOutput,
      pinnedKeys,
      historyRangePinned,
      isPinSaving,
      togglePin,
      toggleHistoryRangePin,
      workflowControls,
      user?.id,
      currentSessionId,
      decision,
      isDecisionComposer,
    ],
  );
};
