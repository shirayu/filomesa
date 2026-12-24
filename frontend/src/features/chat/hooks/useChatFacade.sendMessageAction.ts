import type { QueryClient } from "@tanstack/react-query";
import type { MutableRefObject } from "react";
import { useCallback, useEffect, useRef } from "react";
import { triggerChatHistoryReconciliation } from "@/features/chat/sessions/chatHistoryReconciliationTrigger";
import { runSerializedChatSave } from "@/features/chat/sessions/chatSaveCoordinator";
import { chatSessionService } from "@/features/chat/sessions/chatSessionService";
import { createChatBoundaryKeyForSessionState } from "@/features/chat/shared/chatBoundaryKey";
import { useLatestRef } from "@/hooks/useLatestRef";
import { MESSAGE_ROLE, type MessageRole } from "@/types/api/contracts.gen";
import type { Message } from "@/types/chat";
import type { ChatBoundaryKey, MessageId, SessionId } from "@/types/semantic-types.gen";
import { useChatFacadeDecisionSave } from "./useChatFacade.decisionSave";
import { type SendMessageOptions, sendMessageWithAutomation } from "./useChatFacade.sendMessage";

interface UseChatFacadeSendMessageParams {
  isTempMode: boolean;
  currentSessionId: SessionId | undefined;
  isLoading: boolean;
  activeBranchMessages: Message[];
  chatPromptConfig: Parameters<typeof sendMessageWithAutomation>[0]["chatPromptConfig"];
  hasUserMessageSubmittedAutomation: boolean;
  addMessage: Parameters<typeof sendMessageWithAutomation>[0]["addMessage"];
  removeMessage: Parameters<typeof sendMessageWithAutomation>[0]["removeMessage"];
  activeMessageId: MessageId | null;
  setActiveMessageId: (messageId: MessageId | null) => void;
  triggerUserMessageSubmitted: Parameters<typeof sendMessageWithAutomation>[0]["triggerUserMessageSubmitted"];
  executeAssistantStream: Parameters<typeof sendMessageWithAutomation>[0]["executeAssistantStream"];
  applyCanonicalMessage: NonNullable<Parameters<typeof sendMessageWithAutomation>[0]["applyCanonicalMessage"]>;
  onSessionSaved: Parameters<typeof sendMessageWithAutomation>[0]["onSessionSaved"];
  buildRequestMessages: Parameters<typeof sendMessageWithAutomation>[0]["buildRequestMessages"];
  onGenerationPendingChange: Parameters<typeof sendMessageWithAutomation>[0]["onGenerationPendingChange"];
  queryClient: QueryClient;
}

interface SendAttemptState {
  boundaryKey: ChatBoundaryKey;
  controller: AbortController;
  phase: "preparing" | "generation";
}

const createPreparationCallbacks = ({
  attempt,
  activeAttemptRef,
  mountedRef,
  currentBoundaryKeyRef,
  removeMessage,
  onGenerationPendingChange,
  options,
  activeMessageId,
  setActiveMessageId,
  isTempMode,
  currentSessionId,
  queryClient,
}: {
  attempt: SendAttemptState | null;
  activeAttemptRef: MutableRefObject<SendAttemptState | null>;
  mountedRef: MutableRefObject<boolean>;
  currentBoundaryKeyRef: MutableRefObject<ChatBoundaryKey>;
  removeMessage: UseChatFacadeSendMessageParams["removeMessage"];
  onGenerationPendingChange: UseChatFacadeSendMessageParams["onGenerationPendingChange"];
  options: SendMessageOptions | undefined;
  activeMessageId: MessageId | null;
  setActiveMessageId: (messageId: MessageId | null) => void;
  isTempMode: boolean;
  currentSessionId: SessionId | undefined;
  queryClient: QueryClient;
}) => {
  if (!attempt) return {};
  const isCurrent = () =>
    mountedRef.current && activeAttemptRef.current === attempt && currentBoundaryKeyRef.current === attempt.boundaryKey;
  const reconcile = async () => {
    if (!currentSessionId || isTempMode) return;
    try {
      await triggerChatHistoryReconciliation(queryClient, currentSessionId, "mutation-completion");
    } catch {
      // The history query owns recovery failure and retains its mutation gate.
    }
  };
  return {
    preparationSignal: attempt.controller.signal,
    isPreparationCurrent: isCurrent,
    onGenerationHandoff: () => {
      attempt.phase = "generation";
    },
    removeMessage,
    onPreparationCanceled: async (reason: "canceled" | "failed") => {
      setActiveMessageId(activeMessageId);
      await options?.onPreparationCanceled?.(reason);
      if (activeAttemptRef.current === attempt) {
        activeAttemptRef.current = null;
        onGenerationPendingChange?.(false);
      }
      await reconcile();
    },
    onLatePreparationSettled: reconcile,
    onGenerationPendingChange: (pending: boolean) => {
      if (isCurrent()) onGenerationPendingChange?.(pending);
    },
  };
};

const beginSendAttempt = ({
  activeAttemptRef,
  saveOnlyInFlightRef,
  currentBoundaryKeyRef,
  shouldReply,
  isTempMode,
}: {
  activeAttemptRef: MutableRefObject<SendAttemptState | null>;
  saveOnlyInFlightRef: MutableRefObject<boolean>;
  currentBoundaryKeyRef: MutableRefObject<ChatBoundaryKey>;
  shouldReply: boolean;
  isTempMode: boolean;
}): { busy: true } | { busy: false; isSaveOnly: boolean; attempt: SendAttemptState | null } => {
  if (activeAttemptRef.current || (!isTempMode && saveOnlyInFlightRef.current)) return { busy: true };
  const isSaveOnly = !shouldReply && !isTempMode;
  if (isSaveOnly) saveOnlyInFlightRef.current = true;
  const attempt = shouldReply
    ? { boundaryKey: currentBoundaryKeyRef.current, controller: new AbortController(), phase: "preparing" as const }
    : null;
  if (attempt) activeAttemptRef.current = attempt;
  return { busy: false, isSaveOnly, attempt };
};

export const useChatFacadeSendMessage = ({
  isTempMode,
  currentSessionId,
  isLoading,
  activeBranchMessages,
  chatPromptConfig,
  hasUserMessageSubmittedAutomation,
  addMessage,
  triggerUserMessageSubmitted,
  executeAssistantStream,
  applyCanonicalMessage,
  onSessionSaved,
  buildRequestMessages,
  onGenerationPendingChange,
  removeMessage,
  activeMessageId,
  setActiveMessageId,
  queryClient,
}: UseChatFacadeSendMessageParams) => {
  const saveOnlyInFlightRef = useRef(false);
  const currentBoundaryKey = createChatBoundaryKeyForSessionState({ isTempMode, currentSessionId });
  const currentBoundaryKeyRef = useLatestRef(currentBoundaryKey);
  const activeMessageIdRef = useLatestRef(activeMessageId);
  const mountedRef = useRef(true);
  const activeSendRef = useRef<{
    boundaryKey: ChatBoundaryKey;
    controller: AbortController;
    phase: "preparing" | "generation";
  } | null>(null);

  useEffect(() => {
    mountedRef.current = true;
    const activeSend = activeSendRef.current;
    if (activeSend && activeSend.boundaryKey !== currentBoundaryKey) {
      if (activeSend.phase === "preparing") {
        activeSend.controller.abort();
        onGenerationPendingChange?.(false);
      }
    }
    return () => {
      mountedRef.current = false;
      const currentSend = activeSendRef.current;
      if (currentSend?.phase === "preparing") currentSend.controller.abort();
    };
  }, [currentBoundaryKey, onGenerationPendingChange]);

  const cancelSendPreparation = useCallback(() => {
    const activeSend = activeSendRef.current;
    if (activeSend?.phase !== "preparing") return false;
    activeSend.controller.abort();
    return true;
  }, []);

  const sendMessage = useCallback(
    async (inputValue: string, role: MessageRole = MESSAGE_ROLE.USER, options?: SendMessageOptions) => {
      const shouldReply = options?.shouldGenerateResponse ?? role === MESSAGE_ROLE.USER;
      const admission = beginSendAttempt({
        activeAttemptRef: activeSendRef,
        saveOnlyInFlightRef,
        currentBoundaryKeyRef,
        shouldReply,
        isTempMode,
      });
      if (admission.busy) {
        return { admission: "not-requested", reason: "busy", status: "noop" } as const;
      }
      const { isSaveOnly, attempt: sendAttempt } = admission;
      try {
        return await sendMessageWithAutomation({
          inputValue,
          attachmentParts: options?.attachmentParts,
          role,
          shouldGenerateResponse: options?.shouldGenerateResponse,
          isLoading,
          sessionId: currentSessionId,
          messages: activeBranchMessages,
          chatPromptConfig,
          hasUserMessageSubmittedAutomation,
          addMessage,
          triggerUserMessageSubmitted,
          executeAssistantStream,
          onGenerationPendingChange,
          ...createPreparationCallbacks({
            attempt: sendAttempt,
            activeAttemptRef: activeSendRef,
            mountedRef,
            currentBoundaryKeyRef,
            removeMessage,
            activeMessageId: activeMessageIdRef.current,
            setActiveMessageId,
            onGenerationPendingChange,
            options,
            isTempMode,
            currentSessionId,
            queryClient,
          }),
          buildRequestMessages,
          onAdmitted: options?.onAdmitted,
          isTempMode,
          saveOnlyMessage: (saveMessages) =>
            runSerializedChatSave(createChatBoundaryKeyForSessionState({ isTempMode, currentSessionId }), () =>
              chatSessionService.saveSession(saveMessages, currentSessionId),
            ),
          applyCanonicalMessage,
          onSessionSaved,
        });
      } finally {
        if (isSaveOnly) saveOnlyInFlightRef.current = false;
        if (sendAttempt && activeSendRef.current === sendAttempt) activeSendRef.current = null;
      }
    },
    [
      // biome-ignore lint/nursery/useReactCompiler: Biome 2.6.11 misreads the dependencies of a callback that contains try/finally
      activeBranchMessages,
      addMessage,
      applyCanonicalMessage,
      buildRequestMessages,
      chatPromptConfig,
      currentSessionId,
      executeAssistantStream,
      hasUserMessageSubmittedAutomation,
      isLoading,
      isTempMode,
      onGenerationPendingChange,
      removeMessage,
      queryClient,
      setActiveMessageId,
      onSessionSaved,
      triggerUserMessageSubmitted,
      activeMessageIdRef,
      currentBoundaryKeyRef,
    ],
  );

  const saveDecisionPair = useChatFacadeDecisionSave({
    isTempMode,
    currentSessionId,
    addMessage,
    applyCanonicalMessage,
    onSessionSaved,
  });

  return { sendMessage, cancelSendPreparation, saveDecisionPair };
};
