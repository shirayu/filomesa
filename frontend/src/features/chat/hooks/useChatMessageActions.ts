import { useTranslation } from "react-i18next";
import { collectAncestorMessages } from "@/features/chat/messages/tree";
import { createMutationResponsePersistenceEvidence } from "@/features/chat/persistence/evidence";
import { isSessionMutationGateClosed } from "@/features/chat/sessions/chatSaveCoordinator";
import { chatSessionService } from "@/features/chat/sessions/chatSessionService";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import { MESSAGE_ROLE, PERSISTED_MUTATION_STEP_KIND } from "@/types/api/contracts.gen";
import type { Message } from "@/types/chat";
import { createAssistantMessage, createTemporaryMessageId } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";
import {
  BEFORE_STREAM_START_REQUEST_SOURCE_KIND,
  USER_MESSAGE_SUBMITTED_SOURCE_KIND,
} from "@/types/workflow/contracts.gen";
import type {
  MessageActionCallbacks,
  MessageActionDependencies,
  PersistedMessageActionResult,
} from "./useChatMessageActionsTypes";
import { applySavedCanonicalMessage, buildResentUserMessage } from "./useChatMessageActionsUtils";
import { createContinueAssistantMessageAction } from "./useChatMessageContinuationAction";
import { createEditMessageAction } from "./useChatMessageEditAction";
import { createSaveEditedMessage } from "./useChatMessageEditPersistence";
import {
  createNonNotifyingNoopResult,
  createNotifyingNoopResult,
  createResendUserMessageSavedResult,
  type ExistingSessionPersistenceEvidence,
  NOOP_NOTIFY_REASON,
  PERSISTED_ACTION_KIND,
  streamFinalStateToPersistedActionResult,
} from "./useChatPersistedActionOutcome";

export type {
  MessageActionCallbacks,
  MessageActionDependencies,
  MessageOperationState,
} from "./useChatMessageActionsTypes";

export const useChatMessageActions = (callbacks: MessageActionCallbacks, deps: MessageActionDependencies) => {
  const { handleError: handleApiError } = useApiErrorHandler("chat");
  const { t } = useTranslation();
  const isCurrentSessionMutationGateClosed = () =>
    !deps.isTempMode && Boolean(deps.currentSessionId && isSessionMutationGateClosed(deps.currentSessionId));
  const regenerateAssistantMessage = async (messageId: MessageId): Promise<PersistedMessageActionResult> => {
    if (isCurrentSessionMutationGateClosed()) return createNonNotifyingNoopResult();
    if (deps.isLoading) {
      return createNotifyingNoopResult(NOOP_NOTIFY_REASON.BUSY);
    }

    const targetNode = deps.chatTree.nodeMap.get(messageId);
    if (targetNode?.message.role !== MESSAGE_ROLE.ASSISTANT) {
      return createNotifyingNoopResult(NOOP_NOTIFY_REASON.REGENERATE_TARGET_NOT_ASSISTANT);
    }
    const parentChatMessageId = targetNode.message.parent_chat_message_id;
    if (!parentChatMessageId) {
      return createNotifyingNoopResult(NOOP_NOTIFY_REASON.REGENERATE_NO_PARENT);
    }

    const parentNode = deps.chatTree.nodeMap.get(parentChatMessageId);
    if (parentNode?.message.role !== MESSAGE_ROLE.USER) {
      return createNotifyingNoopResult(NOOP_NOTIFY_REASON.REGENERATE_PARENT_NOT_USER);
    }

    const branchToParent = collectAncestorMessages(deps.chatTree, parentChatMessageId);
    if (branchToParent.length === 0) {
      return createNotifyingNoopResult(NOOP_NOTIFY_REASON.REGENERATE_EMPTY_BRANCH);
    }

    const parentMessage = branchToParent[branchToParent.length - 1];
    const historyBeforeParent = branchToParent.slice(0, -1);
    const requestMessages = deps.buildRequestMessages(historyBeforeParent, parentMessage, deps.chatPromptConfig);
    const assistantMessageId = createTemporaryMessageId();
    const assistantMessage = createAssistantMessage(assistantMessageId, parentChatMessageId);

    callbacks.addMessage(assistantMessage);
    const finalState = await deps.executeAssistantStream(
      requestMessages,
      assistantMessageId,
      messageId,
      undefined,
      undefined,
      {
        kind: BEFORE_STREAM_START_REQUEST_SOURCE_KIND.ASSISTANT_REGENERATE,
        messageId,
        mode: null,
      },
      {
        historyMessages: historyBeforeParent,
        latestMessage: parentMessage,
      },
    );
    return streamFinalStateToPersistedActionResult({
      actionKind: PERSISTED_ACTION_KIND.REGENERATE_ASSISTANT,
      finalState,
      failureStep: PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST,
      expectedMessageIdByStep: { [PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST]: assistantMessageId },
    });
  };

  const runContinueAssistantMessage = createContinueAssistantMessageAction(callbacks, deps);
  const continueAssistantMessage = (command: Parameters<typeof runContinueAssistantMessage>[0]) =>
    isCurrentSessionMutationGateClosed()
      ? Promise.resolve(createNonNotifyingNoopResult())
      : runContinueAssistantMessage(command);

  const saveEditedMessage = createSaveEditedMessage({
    callbacks,
    deps,
    handleError: handleApiError,
    errorMessage: t("chat.edit.failed"),
    onInvalidCanonicalResponse: deps.onInvalidCanonicalResponse,
  });

  const triggerAssistantResponse = async (
    siblingMessage: Message,
    finalMessageId: MessageId,
    sourceMessageId: MessageId | null,
  ): Promise<PersistedMessageActionResult> => {
    try {
      const branchMessages = collectAncestorMessages(deps.chatTree, siblingMessage.parent_chat_message_id);
      const requestMessages = deps.buildRequestMessages(branchMessages, siblingMessage, deps.chatPromptConfig);

      if (deps.hasUserMessageSubmittedAutomation) {
        await deps.triggerUserMessageSubmitted(siblingMessage, {
          kind: USER_MESSAGE_SUBMITTED_SOURCE_KIND.MESSAGE_EDIT,
          messageId: sourceMessageId,
        });
      }
      const assistantMessageId = createTemporaryMessageId();
      const assistantMessage = createAssistantMessage(assistantMessageId, finalMessageId ?? null);
      callbacks.addMessage(assistantMessage);

      const finalState = await deps.executeAssistantStream(
        requestMessages,
        assistantMessageId,
        undefined,
        undefined,
        undefined,
        {
          kind: BEFORE_STREAM_START_REQUEST_SOURCE_KIND.MESSAGE_EDIT,
          messageId: sourceMessageId,
          mode: null,
        },
        {
          historyMessages: branchMessages,
          latestMessage: siblingMessage,
        },
      );
      return streamFinalStateToPersistedActionResult({
        actionKind: PERSISTED_ACTION_KIND.EDIT_SAVE_AND_SUBMIT,
        finalState,
        failureStep: PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST,
        expectedMessageIdByStep: { [PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST]: assistantMessageId },
      });
    } catch {
      // handled in executeAssistantStream
      return { status: "failed", failedStep: PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST };
    }
  };

  const runEditMessage = createEditMessageAction({
    chatTree: deps.chatTree,
    messages: deps.messages,
    activeMessageId: deps.activeMessageId,
    isTempMode: deps.isTempMode,
    currentSessionId: deps.currentSessionId,
    addMessage: callbacks.addMessage,
    setActiveMessageId: callbacks.setActiveMessageId,
    saveEditedMessage,
    triggerAssistantResponse,
  });
  const editMessage: typeof runEditMessage = (command) =>
    isCurrentSessionMutationGateClosed()
      ? Promise.resolve({ status: "rejected", reason: "mutation-unavailable" })
      : runEditMessage(command);

  const saveResentMessage = async (
    siblingMessage: Message,
    updatedMessages: Message[],
  ): Promise<{ message: Message; evidence?: ExistingSessionPersistenceEvidence } | null> => {
    const result = await chatSessionService.saveSession(updatedMessages, deps.currentSessionId);
    const savedMessage = applySavedCanonicalMessage(
      siblingMessage,
      result?.saved_messages,
      callbacks.applyCanonicalMessage,
    );
    if (!savedMessage?.id) {
      return null;
    }
    return {
      message: savedMessage,
      evidence:
        result?.session?.revision && deps.currentSessionId
          ? createMutationResponsePersistenceEvidence({
              sessionId: deps.currentSessionId,
              revision: result.session.revision,
              step: PERSISTED_MUTATION_STEP_KIND.USER_MESSAGE_PERSIST,
              messageId: savedMessage.id,
            })
          : undefined,
    };
  };

  const generateResponseForResent = async (
    targetMessage: Message,
    siblingMessage: Message,
    resendEvidence?: ExistingSessionPersistenceEvidence,
  ): Promise<PersistedMessageActionResult> => {
    const parentChatMessageId = targetMessage.parent_chat_message_id;
    const branchToParent = collectAncestorMessages(deps.chatTree, parentChatMessageId);
    const requestMessages = deps.buildRequestMessages(branchToParent, siblingMessage, deps.chatPromptConfig);

    if (deps.hasUserMessageSubmittedAutomation) {
      await deps.triggerUserMessageSubmitted(siblingMessage, {
        kind: USER_MESSAGE_SUBMITTED_SOURCE_KIND.MESSAGE_RESEND,
        messageId: targetMessage.id ?? null,
      });
    }
    const assistantMessageId = createTemporaryMessageId();
    const assistantMessage = createAssistantMessage(assistantMessageId, siblingMessage.id ?? null);
    if (!assistantMessage.id) {
      return { status: "failed", failedStep: PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST };
    }
    callbacks.addMessage(assistantMessage);

    const finalState = await deps.executeAssistantStream(
      requestMessages,
      assistantMessage.id!,
      undefined,
      undefined,
      undefined,
      {
        kind: BEFORE_STREAM_START_REQUEST_SOURCE_KIND.MESSAGE_RESEND,
        messageId: targetMessage.id ?? null,
        mode: null,
      },
      {
        historyMessages: branchToParent,
        latestMessage: siblingMessage,
      },
    );
    const streamOutcome = streamFinalStateToPersistedActionResult({
      actionKind: PERSISTED_ACTION_KIND.RESEND_USER_MESSAGE,
      finalState,
      failureStep: PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST,
      expectedMessageIdByStep: { [PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST]: assistantMessage.id },
    });
    return createResendUserMessageSavedResult({
      resendEvidence,
      streamOutcome,
      expectedResentUserMessageId: siblingMessage.id,
    });
  };

  const resendUserMessage = async (messageId: MessageId): Promise<PersistedMessageActionResult> => {
    if (isCurrentSessionMutationGateClosed()) return createNonNotifyingNoopResult();
    const targetMessage = deps.messages.find((m) => m.id === messageId);
    if (targetMessage?.role !== MESSAGE_ROLE.USER) {
      throw new Error("Invalid message for resend");
    }

    callbacks.setResendingMessageId(messageId);
    callbacks.setMessageOperationState({ type: "resending", messageId });

    try {
      const siblingMessage = buildResentUserMessage(targetMessage);
      callbacks.addMessage(siblingMessage);
      callbacks.setActiveMessageId(siblingMessage.id ?? null);
      if (!deps.isTempMode && deps.currentSessionId) {
        const updatedMessages = [...deps.messages, siblingMessage];
        const saveResult = await saveResentMessage(siblingMessage, updatedMessages);
        if (!saveResult) {
          return { status: "failed", failedStep: PERSISTED_MUTATION_STEP_KIND.USER_MESSAGE_PERSIST };
        }
        return generateResponseForResent(targetMessage, saveResult.message, saveResult.evidence);
      }

      return generateResponseForResent(targetMessage, siblingMessage);
    } finally {
      callbacks.setResendingMessageId(null);
      callbacks.setMessageOperationState({ type: "idle" });
    }
  };

  return { regenerateAssistantMessage, continueAssistantMessage, editMessage, resendUserMessage };
};
