import { type ReactNode, useCallback, useMemo } from "react";
import type { ChatHeaderSectionProps } from "@/features/chat/components/pageSections/ChatHeaderSection";
import { COMPOSER_KIND } from "@/features/chat/decision/chatModelChoice";
import type { ChatModelChoice } from "@/features/chat/decision/useChatModelChoice";
import type { useChatPageHandlers } from "@/features/chat/facade/useChatPageHandlers";
import type { useChatPageState } from "@/features/chat/facade/useChatPageState";
import { resolveTitleModelCapabilities } from "@/features/chat/services/titleModelCapabilities";
import { useOptionalAuth } from "@/hooks/auth/useAuth";
import { DEFAULT_MODEL_STATE } from "@/hooks/resources/modelControlContext";
import { useUserSetting } from "@/hooks/useUserSetting";
import { USER_ROLE } from "@/types/api/contracts.gen";
import type { ModelLabelDefinition, ModelSettingUpdate } from "@/types/api/types.gen";
import type { MessageId, ModelAnnotationKey } from "@/types/semantic-types.gen";

type ChatPageState = ReturnType<typeof useChatPageState>;
type ChatPageHandlers = ReturnType<typeof useChatPageHandlers>;

type UseChatHeaderPropsParams = {
  state: ChatPageState;
  handlers: Pick<
    ChatPageHandlers,
    | "handleToggleModelPowerClick"
    | "handleAcquireModelLeaseClick"
    | "handleReleaseCurrentTabModelLeaseClick"
    | "releaseAllModelLeases"
    | "hasBranchNavigatorContent"
    | "hasBranchMessages"
    | "handleSaveMemo"
  >;
  choice: ChatModelChoice;
  modelMemoTrigger: ReactNode;
  modelLabelDefinitions: ModelLabelDefinition[];
  copyBranchContent: () => void;
  titleActions: ReactNode;
};

export const useChatHeaderProps = ({
  state,
  handlers,
  choice,
  modelMemoTrigger,
  modelLabelDefinitions,
  copyBranchContent,
  titleActions,
}: UseChatHeaderPropsParams): ChatHeaderSectionProps => {
  const {
    session: {
      departureCommand,
      isTempMode,
      sessionId,
      tempChatTitle,
      setTempChatTitle,
      mutationUnavailableReason,
      autoTitleGeneration,
    },
    models: {
      availableModels,
      selectedModel,
      isLoadingModels,
      runningModels,
      lockedModels,
      getModelPreference,
      modelState: chatModelState,
      getModelState,
      toggleModelPower,
      acquireModelLease,
      releaseCurrentTabModelLease,
      refreshModels,
      reloadModelLabelDefinitions,
      availability,
      partialErrors,
      queryError,
      hasReceivedData,
    },
    chat: {
      data: { isLoading, messages: activeBranchMessages, chatTree, activeMessageId, setActiveMessageId },
    },
    params: {
      workflowManager: { workflows: automationWorkflows },
      modelCapabilities,
    },
    meta: { sessionMeta },
    ui: {
      registerModelSelectToggle,
      isParametersSidebarOpen,
      setIsParametersSidebarOpen,
      setIsParametersSidebarPeekOpen,
      visibleMessageRange,
      onBranchNavigatorOpenChange,
    },
    helpers: { mergeChatParams },
  } = state;
  const { setting } = useUserSetting();

  const selectedModelForTitle = setting.settings.chat.title_generation.title_generation_model_enabled
    ? (setting.settings.chat.title_generation.title_generation_model_id ?? null)
    : selectedModel;
  const titleModelCapabilities =
    resolveTitleModelCapabilities(availableModels.find((model) => model.id === selectedModelForTitle)) ??
    (selectedModelForTitle === selectedModel ? modelCapabilities : undefined);

  const {
    handleToggleModelPowerClick,
    handleAcquireModelLeaseClick,
    handleReleaseCurrentTabModelLeaseClick,
    releaseAllModelLeases,
    hasBranchNavigatorContent,
    hasBranchMessages,
    handleSaveMemo,
  } = handlers;

  // The selector shows the model of the composer in use. Runtime controls follow it, so a Decision model's
  // power and lease are never driven through the chat model.
  const isDecisionKind = choice.kind === COMPOSER_KIND.DECISION;
  const decisionControlModelId = choice.decisionModelId;
  const modelState = isDecisionKind
    ? decisionControlModelId
      ? getModelState(decisionControlModelId)
      : DEFAULT_MODEL_STATE
    : chatModelState;
  const onToggleModelPower = useCallback(() => {
    if (!isDecisionKind) return handleToggleModelPowerClick();
    if (decisionControlModelId) toggleModelPower(decisionControlModelId, refreshModels);
  }, [isDecisionKind, decisionControlModelId, handleToggleModelPowerClick, toggleModelPower, refreshModels]);
  const onAcquireModelLease = useCallback(() => {
    if (!isDecisionKind) return handleAcquireModelLeaseClick();
    if (decisionControlModelId) void acquireModelLease(decisionControlModelId);
  }, [isDecisionKind, decisionControlModelId, handleAcquireModelLeaseClick, acquireModelLease]);
  const onReleaseCurrentTabModelLease = useCallback(() => {
    if (!isDecisionKind) return handleReleaseCurrentTabModelLeaseClick();
    if (decisionControlModelId) void releaseCurrentTabModelLease(decisionControlModelId);
  }, [isDecisionKind, decisionControlModelId, handleReleaseCurrentTabModelLeaseClick, releaseCurrentTabModelLease]);

  const handleSelectBranchNode = useCallback(
    (targetMessageId: MessageId | null) => {
      setActiveMessageId(targetMessageId);
      if (targetMessageId) {
        mergeChatParams({ messageId: targetMessageId });
      }
    },
    [setActiveMessageId, mergeChatParams],
  );

  // Sole owner of the role -> Provider-configuration-capability projection for the model
  // selector empty states. Computed once here and passed as a typed prop/slot to Chat header
  // only; the workflow picker never receives it, so it cannot render an admin route.
  const { user } = useOptionalAuth();
  const canConfigureProviders = user?.role === USER_ROLE.ADMIN;

  return useMemo(
    () => ({
      showTempBanner: isTempMode,
      modelSelector: {
        modelSelection: {
          sortedModels: choice.catalogModels,
          selectedModel: choice.selectedModelId,
          isLoadingModels,
          onSelectModel: choice.select,
          runningModels,
          lockedModels,
          kindSwitch: {
            pending: choice.pendingSwitch,
            onConfirm: choice.confirmSwitch,
            onCancel: choice.cancelSwitch,
          },
        },
        modelAnnotations: {
          getModelPreference,
          modelLabelDefinitions,
          onSaveModelAnnotation: (modelAnnotationKey: ModelAnnotationKey, setting: ModelSettingUpdate) =>
            handleSaveMemo(setting, modelAnnotationKey),
          onReloadModelLabelDefinitions: reloadModelLabelDefinitions,
        },
        runtimeControls: {
          modelState,
          onToggleModelPower,
          onAcquireModelLease,
          onReleaseCurrentTabModelLease,
          onReleaseAllModelLeases: releaseAllModelLeases,
          onRefreshModels: refreshModels,
        },
        catalogStatus: {
          availability,
          partialErrors,
          queryError,
          hasReceivedData,
          canConfigureProviders,
        },
        modelMemoTrigger,
        toggleRegistration: {
          onRegisterModelSelectToggle: registerModelSelectToggle,
        },
      },
      titleControls: {
        titleIdentity: {
          sessionId,
          sessionInfo: sessionMeta,
          isTempMode,
          tempChatTitle,
        },
        titleEditorInputs: {
          canSendMessage: !isLoading && !!selectedModelForTitle,
          selectedModelForTitle,
          modelCapabilities: titleModelCapabilities,
          messages: activeBranchMessages,
          automationWorkflows,
          persistedMutationUnavailableReason: mutationUnavailableReason,
          autoTitleGeneration,
        },
        titleActions,
        onDeleteSession: sessionId ? departureCommand : undefined,
        onTempChatTitleChange: setTempChatTitle,
      },
      branchControls: {
        branchNavigator: {
          tree: chatTree,
          activeMessageId,
          onSelectNode: handleSelectBranchNode,
          hasContent: hasBranchNavigatorContent(),
          visibleMessageRange,
          onOpenChange: onBranchNavigatorOpenChange,
        },
        hasBranchMessages: hasBranchMessages(),
        onCopyBranchContent: copyBranchContent,
      },
      parametersToggle: {
        isPinned: isParametersSidebarOpen ?? true,
        onPinnedChange: setIsParametersSidebarOpen,
        onPeekOpenChange: setIsParametersSidebarPeekOpen,
      },
    }),
    [
      isTempMode,
      choice.catalogModels,
      choice.selectedModelId,
      choice.select,
      choice.pendingSwitch,
      choice.confirmSwitch,
      choice.cancelSwitch,
      selectedModelForTitle,
      titleModelCapabilities,
      isLoadingModels,
      runningModels,
      lockedModels,
      getModelPreference,
      modelLabelDefinitions,
      handleSaveMemo,
      reloadModelLabelDefinitions,
      modelMemoTrigger,
      modelState,
      onToggleModelPower,
      onAcquireModelLease,
      onReleaseCurrentTabModelLease,
      releaseAllModelLeases,
      refreshModels,
      availability,
      partialErrors,
      queryError,
      hasReceivedData,
      canConfigureProviders,
      sessionId,
      sessionMeta,
      departureCommand,
      isLoading,
      activeBranchMessages,
      automationWorkflows,
      mutationUnavailableReason,
      autoTitleGeneration,
      tempChatTitle,
      setTempChatTitle,
      hasBranchNavigatorContent,
      chatTree,
      activeMessageId,
      handleSelectBranchNode,
      hasBranchMessages,
      copyBranchContent,
      titleActions,
      registerModelSelectToggle,
      isParametersSidebarOpen,
      setIsParametersSidebarOpen,
      setIsParametersSidebarPeekOpen,
      visibleMessageRange,
      onBranchNavigatorOpenChange,
    ],
  );
};
