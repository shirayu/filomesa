import { useCallback, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { type AutomationGuardStore, createAutomationGuardStore } from "@/features/chat/automation/guards";
import {
  type AutomationStreamController,
  type AutomationStreamControlStore,
  createAutomationStreamControlStore,
} from "@/features/chat/automation/streamControl";
import type { StreamAutomationRuntime } from "@/features/chat/automation/streamRuntime";
import {
  clearLocalActionOnDefinitiveFailure,
  registerLocalAction,
} from "@/features/chat/sessions/chatLocalActionLedger";
import { startEpisodeBroadcastForStream } from "@/features/chat/sessions/chatSessionGenerationEvents";
import { chatSessionService } from "@/features/chat/sessions/chatSessionService";
import type { LocalStreamLifecycle } from "@/features/chat/sessions/localStreamLifecycle";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import { zChatParams, zChatPromptConfig } from "@/types/api/zod.gen";
import type { ActionId, MessageId, SessionId } from "@/types/semantic-types.gen";
import type { StreamControlFrame } from "../streaming/chatStream.chunks";
import {
  createBeforeStreamStartEvent,
  ensureStreamController,
  finalizeStreamAutomationRuntime,
  getStreamAutomationFlags,
  initializeStreamAutomationRuntime,
  type StreamFinalState,
} from "./useChatStreaming.automation";
import { createPauseState } from "./useChatStreaming.control";
import { toStreamOperationError } from "./useChatStreaming.errors";
import {
  cleanupStreamState,
  createGuardedCallbacks,
  initializeStreamState,
  shouldCommitAfterSignalAbort,
} from "./useChatStreaming.lifecycle";
import { executeStreamWithErrorHandling } from "./useChatStreaming.streamExecution";
import type { StreamingCallbacks, StreamingGenerationData, StreamOptions } from "./useChatStreaming.types";

export type { StreamingCallbacks, StreamingGenerationData, StreamOptions } from "./useChatStreaming.types";

const beginLocalStreamEpisode = (lifecycle: LocalStreamLifecycle | undefined, sessionId: SessionId | undefined) =>
  sessionId ? lifecycle?.begin(sessionId) : undefined;

export const useChatStreaming = (callbacks: StreamingCallbacks) => {
  const [streamingActionId, setStreamingActionId] = useState<ActionId | null>(null);
  const abortControllerRef = useRef<AbortController | null>(null);
  const pauseStateRef = useRef(createPauseState());
  const streamControllerRef = useRef<AutomationStreamController | null>(null);
  const streamControlStoreRef = useRef<AutomationStreamControlStore>(createAutomationStreamControlStore());
  const guardStoreRef = useRef<AutomationGuardStore>(createAutomationGuardStore());
  const streamAutomationRuntimeRef = useRef<StreamAutomationRuntime | null>(null);
  const { extractErrorMessage, normalizeError } = useApiErrorHandler("chat");
  const { t } = useTranslation();

  const recoverSessionRevision = useCallback(async (sessionId: SessionId) => {
    const session = await chatSessionService.getChatSessionMetadata(sessionId);
    return session?.revision;
  }, []);

  const executeStream = useCallback(
    async (options: StreamOptions): Promise<StreamFinalState | null> => {
      const abortPolicy = options.abortPolicy ?? "commit-partial";
      if (options.signal?.aborted) {
        return {
          finalContent: "",
          finalReasoning: "",
          streamStatus: "aborted",
          streamErrorMessage: null,
          persistenceRequired: Boolean(options.sessionId),
          assistantMessagePayload: null,
        };
      }
      const automationFlags = getStreamAutomationFlags(options.automationWorkflows);

      const abortController = initializeStreamState(callbacks, options, abortControllerRef);
      const abortFromExternalSignal = () => abortController.abort();
      options.signal?.addEventListener("abort", abortFromExternalSignal, { once: true });
      let admittedActionId: ActionId | null = null;
      let partialErrorFinalized = false;
      const streamCallbacks = {
        ...callbacks,
        onPartialErrorFinalized: (messageId: MessageId) => {
          partialErrorFinalized = true;
          callbacks.onPartialErrorFinalized?.(messageId);
        },
        onFinish: (messageId: MessageId, data: StreamingGenerationData) => {
          if (partialErrorFinalized && options.sessionId && admittedActionId) {
            data.local_partial_failure = { session_id: options.sessionId, action_id: admittedActionId };
          }
          callbacks.onFinish(messageId, data);
        },
        onControlFrame: (frame: StreamControlFrame) => {
          setStreamingActionId(frame.action_id);
          if (options.sessionId) {
            admittedActionId = frame.action_id;
            registerLocalAction(options.sessionId, frame.action_id, frame.action_kind);
          }
        },
        onLocalActionDefinitiveFailure: () => {
          if (options.sessionId && admittedActionId) {
            clearLocalActionOnDefinitiveFailure(options.sessionId, admittedActionId);
          }
        },
        recoverSessionRevision: callbacks.recoverSessionRevision ?? recoverSessionRevision,
      };
      const guardedCallbacks = createGuardedCallbacks(streamCallbacks, options.signal, abortPolicy);
      pauseStateRef.current.paused = false;
      pauseStateRef.current.waiters = [];
      streamControlStoreRef.current.register(
        options.assistantMessageId,
        ensureStreamController(streamControllerRef, pauseStateRef.current),
      );
      initializeStreamAutomationRuntime(
        streamAutomationRuntimeRef,
        options,
        automationFlags,
        streamControlStoreRef.current,
        guardStoreRef.current,
        options.onNotification,
      );
      const beforeStreamStartEvent = createBeforeStreamStartEvent(options);
      options.onBeforeStreamStartEvent?.(beforeStreamStartEvent);

      // Pair the lossy cross-tab start hint with the terminal edge in `finally`.
      const localStreamEpisode = beginLocalStreamEpisode(callbacks.localStreamLifecycle, options.sessionId);
      let generationEpisode: ReturnType<typeof startEpisodeBroadcastForStream> = null;

      try {
        generationEpisode = startEpisodeBroadcastForStream(options.sessionId);
        const { accumulatedData, finalState } = await executeStreamWithErrorHandling({
          options,
          callbacks: guardedCallbacks,
          abortController,
          pauseState: pauseStateRef.current,
          extractErrorMessage,
          runtimeRef: streamAutomationRuntimeRef,
          automationFlags,
          beforeStreamStartEvent,
          guardStore: guardStoreRef.current,
          t,
          normalizeError,
        });

        if (shouldCommitAfterSignalAbort(abortPolicy, options.signal)) {
          try {
            const streamFinishedResult = await finalizeStreamAutomationRuntime(
              streamAutomationRuntimeRef,
              automationFlags,
              {
                selectedModel: options.selectedModel,
                chatParams:
                  zChatParams.safeParse(accumulatedData.generation_request?.chat_params).data ?? options.chatParams,
                chatPromptConfig:
                  zChatPromptConfig.safeParse(accumulatedData.generation_request?.chat_prompt_config).data ?? null,
                assistantMessageId: options.assistantMessageId,
                regeneratingSourceMessageId: options.regeneratingSourceMessageId,
                continuationSourceMessageId: options.continuationSourceMessageId,
                finishReason: accumulatedData.generation_result?.finish_reason ?? null,
                requestMessages: options.requestMessages,
                onWorkflowDebug: options.onWorkflowDebug,
                accumulatedData,
              },
              finalState,
            );
            guardedCallbacks.onStreamFinished?.(streamFinishedResult);
          } catch (finishError: unknown) {
            const appError = toStreamOperationError(finishError, t, normalizeError);
            guardedCallbacks.onError(appError);
            return {
              ...finalState,
              streamStatus: "error",
              streamErrorMessage: appError.message,
              persistenceEvidence: undefined,
              persistenceEvidenceByStep: undefined,
            };
          }
        }
        return finalState;
      } finally {
        generationEpisode?.stop();
        setStreamingActionId(null);
        options.signal?.removeEventListener("abort", abortFromExternalSignal);
        cleanupStreamState(
          callbacks,
          options.assistantMessageId,
          options.regeneratingSourceMessageId,
          options.continuationSourceMessageId,
          abortControllerRef,
          streamControllerRef,
          pauseStateRef.current,
          streamControlStoreRef.current,
        );
        // Publish the local-stream terminal edge only after the visible stream state has been
        // reset. Visible recovery may synchronously start canonical history application from
        // this notification; publishing it earlier lets the apply owner still observe
        // `isLoading` and hand the settled identity to pending presentation without a later
        // gate-opening apply.
        localStreamEpisode?.end();
      }
    },
    // biome-ignore lint/nursery/useReactCompiler: Biome 2.6.11 misreads the dependencies of a callback that contains try/finally
    [callbacks, extractErrorMessage, normalizeError, recoverSessionRevision, t],
  );

  const abort = useCallback(() => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    streamAutomationRuntimeRef.current?.stop();
    if (streamControllerRef.current) {
      streamControllerRef.current.resume();
    }
  }, []);

  const pause = useCallback(() => {
    streamControllerRef.current?.pause();
  }, []);

  const resume = useCallback(() => {
    streamControllerRef.current?.resume();
  }, []);

  return useMemo(
    () => ({
      executeStream,
      abort,
      pause,
      resume,
      streamingActionId,
    }),
    [abort, executeStream, pause, resume, streamingActionId],
  );
};
