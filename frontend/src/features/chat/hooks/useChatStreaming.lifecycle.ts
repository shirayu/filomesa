import type {
  AutomationStreamController,
  AutomationStreamControlStore,
} from "@/features/chat/automation/streamControl";
import { FINISH_REASON } from "@/types/api/contracts.gen";
import type {
  ChatPromptConfig,
  GenerationContextSelection,
  GenerationRequestSnapshot,
  ProviderRequestOptions,
} from "@/types/api/types.gen";
import type { ChatParams } from "@/types/chat";
import type { MessageId, SessionId, WireModelId } from "@/types/semantic-types.gen";
import type { StreamingCallbacks, StreamingGenerationData, StreamOptions } from "./useChatStreaming";
import type { PauseState } from "./useChatStreaming.control";
import { resetPauseState } from "./useChatStreaming.control";
import { type OperationErrorNormalizer, toStreamOperationError } from "./useChatStreaming.errors";
import type { StreamFailureClassification } from "./useChatStreaming.streamFailureClassification";

export const shouldCommitAfterSignalAbort = (
  abortPolicy: NonNullable<StreamOptions["abortPolicy"]>,
  signal: AbortSignal | undefined,
): boolean => abortPolicy === "commit-partial" || !signal?.aborted;

export const createGuardedCallbacks = (
  callbacks: StreamingCallbacks,
  signal: AbortSignal | undefined,
  abortPolicy: NonNullable<StreamOptions["abortPolicy"]>,
): StreamingCallbacks => {
  if (!signal) return callbacks;
  const shouldRunLiveCallback = () => !signal.aborted;
  const shouldRunFinalCallback = () => shouldCommitAfterSignalAbort(abortPolicy, signal);
  return {
    ...callbacks,
    onContentUpdate: (...args) => {
      if (shouldRunLiveCallback()) callbacks.onContentUpdate(...args);
    },
    onReasoningUpdate: (...args) => {
      if (shouldRunLiveCallback()) callbacks.onReasoningUpdate(...args);
    },
    onModelLoading: (...args) => {
      if (shouldRunLiveCallback()) callbacks.onModelLoading?.(...args);
    },
    onInitializeStreamBuffer: (...args) => {
      if (shouldRunLiveCallback()) callbacks.onInitializeStreamBuffer(...args);
    },
    onReasoningPartIdAssigned: (...args) => {
      if (shouldRunLiveCallback()) callbacks.onReasoningPartIdAssigned(...args);
    },
    onFinish: (...args) => {
      if (shouldRunFinalCallback()) callbacks.onFinish(...args);
    },
    onError: (...args) => {
      if (shouldRunLiveCallback()) callbacks.onError(...args);
    },
    onRemoveMessage: (...args) => {
      if (shouldRunLiveCallback()) callbacks.onRemoveMessage(...args);
    },
    onPartialErrorFinalized: (...args) => {
      if (shouldRunFinalCallback()) callbacks.onPartialErrorFinalized?.(...args);
    },
    onStreamFinished: (...args) => {
      if (shouldRunFinalCallback()) callbacks.onStreamFinished?.(...args);
    },
  };
};

export const initializeStreamState = (
  callbacks: StreamingCallbacks,
  options: StreamOptions,
  abortControllerRef: React.MutableRefObject<AbortController | null>,
): AbortController => {
  callbacks.setIsLoading(true);
  callbacks.setStreamingMessageId(options.assistantMessageId);

  if (options.regeneratingSourceMessageId) {
    callbacks.setRegeneratingMessageId(options.regeneratingSourceMessageId);
    callbacks.setMessageOperationState({ type: "regenerating", messageId: options.regeneratingSourceMessageId });
  }

  if (options.continuationSourceMessageId) {
    callbacks.setMessageOperationState({ type: "continuing", messageId: options.continuationSourceMessageId });
  }

  if (abortControllerRef.current) {
    abortControllerRef.current.abort();
  }

  const abortController = new AbortController();
  abortControllerRef.current = abortController;
  return abortController;
};

export const createInitialGenerationData = (
  selectedModel: WireModelId | null,
  chatParams: ChatParams,
  chatPromptConfig: ChatPromptConfig | null | undefined,
  providerRequestOptions?: ProviderRequestOptions | null,
  contextSelection?: GenerationContextSelection | null,
): StreamingGenerationData => {
  const generation_request: GenerationRequestSnapshot = {
    model: selectedModel,
    chat_params: chatParams,
    chat_prompt_config: chatPromptConfig ?? null,
    ...(providerRequestOptions == null ? {} : { provider_request_options: providerRequestOptions }),
    ...(contextSelection == null ? {} : { context_selection: contextSelection }),
  };

  return { generation_request };
};

export const resolveInitialContextSelection = (
  sessionId: SessionId | undefined,
  contextSelection: GenerationContextSelection | null | undefined,
): GenerationContextSelection | null | undefined => (sessionId ? undefined : contextSelection);

export const handleStreamError = (
  error: unknown,
  classification: StreamFailureClassification,
  callbacks: StreamingCallbacks,
  assistantMessageId: MessageId,
  regeneratingSourceMessageId: MessageId | null | undefined,
  accumulatedData: StreamingGenerationData,
  t: (key: string) => string,
  normalizeError: OperationErrorNormalizer,
): void => {
  const action = classification.terminalAction;
  const appError = classification.streamStatus === "error" ? toStreamOperationError(error, t, normalizeError) : null;

  if (classification.localActionFailureDisposition === "clear-definitive-failure") {
    callbacks.onLocalActionDefinitiveFailure?.();
  }

  if (appError && action.shouldNotifyError && !regeneratingSourceMessageId) {
    callbacks.onError(appError);
  }

  if (action.assistantAction === "adopt-persisted") {
    callbacks.onFinish(assistantMessageId, accumulatedData);
  } else if (action.assistantAction === "finalize-partial") {
    callbacks.onPartialErrorFinalized?.(assistantMessageId);
    callbacks.onFinish(assistantMessageId, {
      ...accumulatedData,
      final_content: accumulatedData.final_content ?? "",
      final_reasoning: accumulatedData.final_reasoning ?? "",
    });
  } else if (action.assistantAction === "finalize-aborted-partial") {
    const abortedData: StreamingGenerationData = {
      ...accumulatedData,
      generation_result: {
        ...accumulatedData.generation_result,
        finish_reason: accumulatedData.generation_result?.finish_reason ?? FINISH_REASON.ABORTED,
      },
      final_content: accumulatedData.final_content ?? "",
      final_reasoning: accumulatedData.final_reasoning ?? "",
    };
    callbacks.onFinish(assistantMessageId, abortedData);
  } else if (action.assistantAction === "remove") {
    callbacks.onRemoveMessage(assistantMessageId);
  }

  if (appError && regeneratingSourceMessageId) {
    throw appError;
  }
};

export const cleanupStreamState = (
  callbacks: StreamingCallbacks,
  assistantMessageId: MessageId,
  regeneratingSourceMessageId: MessageId | null | undefined,
  continuationSourceMessageId: MessageId | null | undefined,
  abortControllerRef: React.MutableRefObject<AbortController | null>,
  streamControllerRef: React.MutableRefObject<AutomationStreamController | null>,
  pauseState: PauseState,
  streamControlStore: AutomationStreamControlStore,
): void => {
  resetPauseState(pauseState);
  callbacks.onModelLoading?.(null);
  callbacks.setIsLoading(false);
  callbacks.setStreamingMessageId(null);

  if (regeneratingSourceMessageId) {
    callbacks.setRegeneratingMessageId((current) => (current === regeneratingSourceMessageId ? null : current));
    callbacks.setMessageOperationState((current) =>
      current.type === "regenerating" && current.messageId === regeneratingSourceMessageId ? { type: "idle" } : current,
    );
  }

  if (continuationSourceMessageId) {
    callbacks.setMessageOperationState((current) =>
      current.type === "continuing" && current.messageId === continuationSourceMessageId ? { type: "idle" } : current,
    );
  }

  abortControllerRef.current = null;
  streamControllerRef.current = null;
  streamControlStore.register(assistantMessageId, null);
};
