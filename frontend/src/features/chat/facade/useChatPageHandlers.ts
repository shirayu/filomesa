import { useCallback } from "react";
import type { ContinueMessageCommand, EditMessageCommand, EditMessageResult } from "@/features/chat/messages/editing";
import { getSiblingNodes, resolveActiveBranchMessages, resolveActiveBranchNodes } from "@/features/chat/messages/tree";
import { CHAT_ROLE_OPTIONS, type ChatAuthoringMode } from "@/features/chat/shared/roles";
import { MESSAGE_ROLE, PERSISTED_MUTATION_STEP_KIND } from "@/types/api/contracts.gen";
import type { ModelSettingUpdate } from "@/types/api/types.gen";
import type { RenderableAttachmentPart } from "@/types/chat";
import type { MessageId, ModelAnnotationKey, WireModelId } from "@/types/semantic-types.gen";
import { applyPersistedActionOutcomeToSaveStatus } from "./persistedActionSaveStatus";
import { useChatDeletionHandlers } from "./useChatDeletionHandlers";
import { editResultToSaveStatusOutcome, noopNotifyReasonMessage } from "./useChatPageHandlers.saveStatusOutcome";
import type { useChatPageState } from "./useChatPageState";

type ChatPageState = ReturnType<typeof useChatPageState>;

export const useChatPageHandlers = (state: ChatPageState) => {
  const {
    session: { sessionId, currentSessionId, pendingActiveMessageIdAfterDeleteRef, isTempMode, saveStatusController },
    chat: {
      data: { allMessages, activeMessageId, isLoading, chatTree },
      actions: {
        sendMessage,
        cancelSendPreparation,
        stopMessage,
        regenerateAssistantMessage,
        continueAssistantMessage,
        editMessage,
        resendUserMessage,
        removeMessage,
        removeMessageWithSiblings,
      },
    },
    ui: { selectedRole, setSelectedRole, textareaRef },
    models: {
      selectedModel,
      selectModel,
      toggleModelPower,
      refreshModels,
      acquireModelLease,
      releaseCurrentTabModelLease,
      releaseAllModelLeases,
      updateModelPreference,
    },
    helpers: { mergeChatParams, queryClient, handleError, handleSuccess, t },
  } = state;
  const applySaveStatusOutcome = useCallback(
    (outcome: Parameters<typeof applyPersistedActionOutcomeToSaveStatus>[0]["outcome"]) =>
      applyPersistedActionOutcomeToSaveStatus({
        outcome,
        isTempMode,
        currentSessionId,
        saveStatusController,
        onNotifyRequired: (reason) =>
          handleError(new Error(`ACTION_NOOP:${reason}`), noopNotifyReasonMessage(reason, t)),
      }),
    [currentSessionId, handleError, isTempMode, saveStatusController, t],
  );

  const handleModelSelection = useCallback(
    (modelId: WireModelId) => {
      if (!sessionId) {
        mergeChatParams({ model: modelId });
      }
      void selectModel(modelId);
    },
    [sessionId, mergeChatParams, selectModel],
  );

  const handleToggleModelPowerClick = useCallback(() => {
    if (!selectedModel) {
      return;
    }
    toggleModelPower(selectedModel, refreshModels);
  }, [selectedModel, toggleModelPower, refreshModels]);

  const handleAcquireModelLeaseClick = useCallback(() => {
    if (!selectedModel) {
      return;
    }
    void acquireModelLease(selectedModel);
  }, [acquireModelLease, selectedModel]);

  const handleReleaseCurrentTabModelLeaseClick = useCallback(() => {
    if (!selectedModel) return;
    void releaseCurrentTabModelLease(selectedModel);
  }, [releaseCurrentTabModelLease, selectedModel]);

  const focusTextarea = useCallback(() => {
    if (textareaRef.current) {
      textareaRef.current.focus();
    }
  }, [textareaRef]);

  const handleSendMessage = useCallback(
    async (inputValue: string, attachmentParts?: RenderableAttachmentPart[], onAdmitted?: () => void) => {
      if ((!inputValue.trim() && (!attachmentParts || attachmentParts.length === 0)) || isLoading) return;
      const { role, shouldGenerateResponse } = CHAT_ROLE_OPTIONS[selectedRole];
      const result = await sendMessage(inputValue, role, { shouldGenerateResponse, attachmentParts, onAdmitted });
      if (result.admission === "admitted") {
        applySaveStatusOutcome(result);
        if (selectedRole === MESSAGE_ROLE.SYSTEM) setSelectedRole(MESSAGE_ROLE.USER);
      } else {
        handleError(new Error(`SEND_REJECTED:${result.reason}`), t("chat.failure.sendBlocked"));
      }
      return result;
    },
    [applySaveStatusOutcome, handleError, isLoading, selectedRole, sendMessage, setSelectedRole, t],
  );

  const handleCancelSendPreparation = useCallback(() => {
    if (!cancelSendPreparation()) stopMessage();
  }, [cancelSendPreparation, stopMessage]);

  const handleRoleChange = useCallback(
    (role: ChatAuthoringMode) => {
      setSelectedRole(role);
    },
    [setSelectedRole],
  );

  const handleRegenerateMessage = useCallback(
    async (messageId: MessageId) => {
      try {
        const result = await regenerateAssistantMessage(messageId);
        applySaveStatusOutcome(result);
      } catch (error) {
        applySaveStatusOutcome({
          status: "failed",
          failedStep: PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST,
          error,
        });
        handleError(error, t("chat.regenerate.failed"));
      }
    },
    [applySaveStatusOutcome, regenerateAssistantMessage, handleError, t],
  );

  const handleContinueMessage = useCallback(
    async (command: ContinueMessageCommand) => {
      try {
        const result = await continueAssistantMessage(command);
        applySaveStatusOutcome(result);
      } catch (error) {
        if (command.signal.aborted) return;
        applySaveStatusOutcome({
          status: "failed",
          failedStep: PERSISTED_MUTATION_STEP_KIND.CONTINUATION_MESSAGE_PERSIST,
          error,
        });
        handleError(error, t("chat.regenerate.failed"));
        throw error;
      }
    },
    [applySaveStatusOutcome, continueAssistantMessage, handleError, t],
  );

  const handleEditMessage = useCallback(
    async (command: EditMessageCommand): Promise<EditMessageResult> => {
      if (!isTempMode && !currentSessionId) {
        handleError(new Error("SESSION_NOT_READY"), t("chat.sessionNotReady"));
        return { status: "rejected", reason: "boundary" };
      }

      try {
        const result = await editMessage(command);
        const saveStatusOutcome = editResultToSaveStatusOutcome(result);
        if (saveStatusOutcome) applySaveStatusOutcome(saveStatusOutcome);
        return result;
      } catch (error) {
        applySaveStatusOutcome({ status: "failed", failedStep: PERSISTED_MUTATION_STEP_KIND.MESSAGE_SAVE, error });
        handleError(error, t("chat.edit.failed"));
        return { status: "failed", error, retryable: true };
      }
    },
    [applySaveStatusOutcome, currentSessionId, editMessage, handleError, isTempMode, t],
  );

  const handleResendUserMessage = useCallback(
    async (messageId: MessageId) => {
      if (!isTempMode && !currentSessionId) {
        handleError(new Error("SESSION_NOT_READY"), t("chat.sessionNotReady"));
        return;
      }

      try {
        const result = await resendUserMessage(messageId);
        applySaveStatusOutcome(result);
      } catch (error) {
        applySaveStatusOutcome({
          status: "failed",
          failedStep: PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST,
          error,
        });
        handleError(error, t("chat.resend.failed"));
      }
    },
    [applySaveStatusOutcome, currentSessionId, resendUserMessage, handleError, isTempMode, t],
  );

  const { handleDeleteMessage, handleDeleteMessageWithSiblings } = useChatDeletionHandlers({
    currentSessionId,
    isTempMode,
    allMessages,
    activeMessageId,
    chatTree,
    pendingActiveMessageIdAfterDeleteRef,
    removeMessage,
    removeMessageWithSiblings,
    queryClient,
    handleSuccess,
    handleError,
    t,
  });

  const handleSaveMemo = useCallback(
    async (setting: ModelSettingUpdate, modelAnnotationKey?: ModelAnnotationKey) => {
      try {
        if (!modelAnnotationKey) return;
        await updateModelPreference(modelAnnotationKey, setting);
      } catch (error) {
        handleError(error, t("models.annotation.saveFailed"));
        throw error;
      }
    },
    [handleError, t, updateModelPreference],
  );

  const hasBranchNavigatorContent = useCallback(() => {
    const branchNodes = resolveActiveBranchNodes(chatTree, activeMessageId);
    if (branchNodes.length === 0) {
      return false;
    }

    return branchNodes.some((node) => {
      const siblings = getSiblingNodes(chatTree, node.message.id ?? null);
      return siblings.length > 1;
    });
  }, [chatTree, activeMessageId]);

  const hasBranchMessages = useCallback(() => {
    const branchMessages = resolveActiveBranchMessages(chatTree, activeMessageId);
    return branchMessages.length > 0;
  }, [chatTree, activeMessageId]);

  return {
    handleModelSelection,
    handleToggleModelPowerClick,
    handleAcquireModelLeaseClick,
    handleReleaseCurrentTabModelLeaseClick,
    releaseAllModelLeases,
    focusTextarea,
    handleSendMessage,
    handleCancelSendPreparation,
    handleRoleChange,
    handleRegenerateMessage,
    handleContinueMessage,
    handleEditMessage,
    handleResendUserMessage,
    handleDeleteMessage,
    handleDeleteMessageWithSiblings,
    handleSaveMemo,
    hasBranchNavigatorContent,
    hasBranchMessages,
  };
};
