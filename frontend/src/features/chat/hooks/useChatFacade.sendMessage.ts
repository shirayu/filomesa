import { findUniqueSavedCanonicalMessage } from "@/features/chat/hooks/useChatMessageActionsUtils";
import { isSessionMutationGateClosed } from "@/features/chat/sessions/chatSaveCoordinator";
import { MESSAGE_ROLE, PERSISTED_MUTATION_STEP_KIND } from "@/types/api/contracts.gen";
import type { Message, RenderableAttachmentPart } from "@/types/chat";
import { createMessageWithRole } from "@/types/chat";
import type { SessionId } from "@/types/semantic-types.gen";
import type { SendMessageResult, SendMessageWithAutomationInput } from "./useChatFacade.sendMessage.types";
import { executeGeneratingSend } from "./useChatFacade.sendPreparation";
import type { PersistedMessageActionResult } from "./useChatPersistedActionOutcome";
import { createNonNotifyingNoopResult, createSaveOnlyMessageSavedResult } from "./useChatPersistedActionOutcome";

export type {
  SendMessageOptions,
  SendMessageResult,
  SendMessageWithAutomationInput,
} from "./useChatFacade.sendMessage.types";

const isEmptySendInput = (inputValue: string, attachmentParts?: RenderableAttachmentPart[]): boolean =>
  !inputValue.trim() && (!attachmentParts || attachmentParts.length === 0);

/**
 * A closed persisted-mutation gate (cross-tab hint or 409, awaiting canonical recovery) must
 * reject a blocked send before the optimistic user/assistant messages are ever added to visible
 * state, not after; the executeAssistantStream/executeResolvedStream gate check runs too late to
 * prevent that local dirty state (persisted mutation gate contract).
 */
const isSendBlockedByGate = (sessionId: SessionId | undefined): boolean =>
  sessionId !== undefined && isSessionMutationGateClosed(sessionId);

const isPersistedParent = (parent: Message | undefined, sessionId: SessionId | undefined): boolean =>
  parent === undefined || sessionId === undefined || parent.session_id === sessionId;

const isInvalidResponseParent = ({
  shouldReply,
  isTempMode,
  parentMessage,
  sessionId,
}: {
  shouldReply: boolean;
  isTempMode: boolean;
  parentMessage: Message | undefined;
  sessionId: SessionId | undefined;
}): boolean => shouldReply && !isTempMode && !isPersistedParent(parentMessage, sessionId);

const persistNonGeneratingMessage = async ({
  messages,
  userMessage,
  saveOnlyMessage,
  applyCanonicalMessage,
  onSessionSaved,
}: {
  messages: Message[];
  userMessage: Message;
  saveOnlyMessage: NonNullable<SendMessageWithAutomationInput["saveOnlyMessage"]>;
  applyCanonicalMessage: NonNullable<SendMessageWithAutomationInput["applyCanonicalMessage"]>;
  onSessionSaved?: SendMessageWithAutomationInput["onSessionSaved"];
}): Promise<PersistedMessageActionResult> => {
  try {
    const result = await saveOnlyMessage([...messages, userMessage]);
    const savedMessages = result?.saved_messages;
    const savedSessionId = result?.session?.id;
    const revision = result?.session?.revision;
    if (!Array.isArray(savedMessages)) {
      return { status: "failed", failedStep: PERSISTED_MUTATION_STEP_KIND.MESSAGE_SAVE };
    }
    const savedMessage = findUniqueSavedCanonicalMessage(userMessage, savedMessages);
    if (!savedMessage?.id || !savedSessionId || revision === undefined) {
      return { status: "failed", failedStep: PERSISTED_MUTATION_STEP_KIND.MESSAGE_SAVE };
    }
    applyCanonicalMessage(userMessage.id, savedMessage);
    onSessionSaved?.(result);
    return createSaveOnlyMessageSavedResult({ sessionId: savedSessionId, revision, messageId: savedMessage.id });
  } catch (error) {
    return {
      status: "failed",
      failedStep: PERSISTED_MUTATION_STEP_KIND.MESSAGE_SAVE,
      error,
    };
  }
};

const handleNonGeneratingMessage = async ({
  isTempMode,
  messages,
  userMessage,
  addMessage,
  onAdmitted,
  saveOnlyMessage,
  applyCanonicalMessage,
  onSessionSaved,
}: {
  isTempMode: boolean;
  messages: Message[];
  userMessage: Message;
  addMessage: (message: Message) => void;
  onAdmitted?: () => void;
  saveOnlyMessage?: SendMessageWithAutomationInput["saveOnlyMessage"];
  applyCanonicalMessage?: SendMessageWithAutomationInput["applyCanonicalMessage"];
  onSessionSaved?: SendMessageWithAutomationInput["onSessionSaved"];
}): Promise<PersistedMessageActionResult> => {
  onAdmitted?.();
  addMessage(userMessage);
  if (isTempMode) {
    return createNonNotifyingNoopResult();
  }
  if (!saveOnlyMessage || !applyCanonicalMessage) {
    return { status: "failed", failedStep: PERSISTED_MUTATION_STEP_KIND.MESSAGE_SAVE };
  }
  return persistNonGeneratingMessage({
    messages,
    userMessage,
    saveOnlyMessage,
    applyCanonicalMessage,
    onSessionSaved,
  });
};

export const sendMessageWithAutomation = async ({
  inputValue,
  attachmentParts,
  role,
  shouldGenerateResponse,
  isLoading,
  sessionId,
  messages,
  chatPromptConfig,
  hasUserMessageSubmittedAutomation,
  addMessage,
  triggerUserMessageSubmitted,
  executeAssistantStream,
  onGenerationPendingChange,
  preparationSignal,
  isPreparationCurrent,
  onGenerationHandoff,
  removeMessage,
  onPreparationCanceled,
  onLatePreparationSettled,
  buildRequestMessages,
  onAdmitted,
  isTempMode = false,
  saveOnlyMessage,
  applyCanonicalMessage,
  onSessionSaved,
}: SendMessageWithAutomationInput): Promise<SendMessageResult> => {
  if (isEmptySendInput(inputValue, attachmentParts)) {
    return { admission: "not-requested", reason: "empty-input", status: "noop" };
  }
  if (isLoading) {
    return { admission: "not-requested", reason: "busy", status: "noop" };
  }
  if (isSendBlockedByGate(sessionId)) {
    return { admission: "blocked-before-admission", reason: "session-mutation-gate" };
  }
  const parentMessage = messages[messages.length - 1];
  const parentChatMessageId = parentMessage?.id ?? null;
  const userMessage = createMessageWithRole(inputValue, role, parentChatMessageId, attachmentParts);
  if (!userMessage.id) {
    return { admission: "blocked-before-admission", reason: "invalid-message" };
  }
  const shouldReply = shouldGenerateResponse ?? role === MESSAGE_ROLE.USER;

  if (isInvalidResponseParent({ shouldReply, isTempMode, parentMessage, sessionId })) {
    return { admission: "blocked-before-admission", reason: "invalid-message" };
  }

  if (!shouldReply) {
    return {
      admission: "admitted",
      ...(await handleNonGeneratingMessage({
        isTempMode,
        messages,
        userMessage,
        addMessage,
        onAdmitted,
        saveOnlyMessage,
        applyCanonicalMessage,
        onSessionSaved,
      })),
    };
  }

  return executeGeneratingSend({
    inputValue,
    attachmentParts,
    role,
    shouldGenerateResponse,
    isLoading,
    sessionId,
    messages,
    chatPromptConfig,
    hasUserMessageSubmittedAutomation,
    addMessage,
    triggerUserMessageSubmitted,
    executeAssistantStream,
    onGenerationPendingChange,
    preparationSignal,
    isPreparationCurrent,
    onGenerationHandoff,
    removeMessage,
    onPreparationCanceled,
    onLatePreparationSettled,
    buildRequestMessages,
    onAdmitted,
    isTempMode,
    saveOnlyMessage,
    applyCanonicalMessage,
    onSessionSaved,
    userMessage,
  });
};
