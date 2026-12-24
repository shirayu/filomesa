import type { QueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";
import { chatSessionService } from "@/features/chat/sessions/chatSessionService";
import type { ActionId, MessageId, SessionId } from "@/types/semantic-types.gen";
import type { PersistedMessageActionResult } from "./useChatPersistedActionOutcome";
import { runStopMessage, type StopStreamState, type StopTarget } from "./useChatStreaming.stop";

export interface UseStopStreamStateOptions {
  currentSessionId: SessionId | undefined;
  streamingMessageId: MessageId | null;
  streamingActionId: ActionId | null;
  isLoading: boolean;
  abortLocalStream: () => void;
  onSessionGone: (sessionId: SessionId) => void;
  onStopError: (error: unknown) => void;
  onStopPersistedActionOutcome?: (outcome: PersistedMessageActionResult) => void;
  queryClient: QueryClient;
}

export interface UseStopStreamStateResult {
  stopState: StopStreamState;
  stopMessage: () => Promise<void>;
  /**
   * Clears stopState/pinnedStopTarget unconditionally. Callers that discard the
   * entire chat (e.g. "New chat") must call this explicitly: it is not covered by
   * the isLoading- or session-change-triggered resets above, since clearing chat
   * state does not by itself change currentSessionId or start a new stream.
   */
  resetStopState: () => void;
}

/**
 * Owns the stop/finalize request state machine for useChatFacade: issuing the stop
 * API call, and resetting stopState when a genuinely new stream starts, or when the
 * pinned stop target is no longer relevant to what the user is looking at (session
 * switched away from the one a failed stop was targeting). Without the latter, a
 * stop-failed in one session leaves Send blocked in every other session too, since
 * isStopBusy treats "stopping"/"stop-failed" the same regardless of which session is
 * active. See docs/frontend/architecture/chat/streaming.md.
 */
export const useStopStreamState = ({
  currentSessionId,
  streamingMessageId,
  streamingActionId,
  isLoading,
  abortLocalStream,
  onSessionGone,
  onStopError,
  onStopPersistedActionOutcome,
  queryClient,
}: UseStopStreamStateOptions): UseStopStreamStateResult => {
  const [stopState, setStopState] = useState<StopStreamState>("idle");
  const pinnedStopTargetRef = useRef<StopTarget | null>(null);
  // A single owner-local pending slot: set when Stop is pressed while the
  // control_frame (and thus the action id) has not yet arrived for the active
  // persisted stream. Resolved by the effect below once streamingActionId lands,
  // or discarded on session change / stream termination without ever calling the
  // backend Stop API. See docs/frontend/architecture/chat/streaming.md.
  const pendingActionIdWaitRef = useRef<{ sessionId: SessionId; assistantMessageId: MessageId } | null>(null);

  const resetStopState = useCallback(() => {
    setStopState("idle");
    pinnedStopTargetRef.current = null;
    pendingActionIdWaitRef.current = null;
  }, []);

  const runStop = useCallback(
    (actionId: ActionId | null) =>
      runStopMessage({
        currentSessionId,
        streamingMessageId,
        streamingActionId: actionId,
        pinnedStopTarget: pinnedStopTargetRef.current,
        getPinnedStopTarget: () => pinnedStopTargetRef.current,
        setStopState,
        setPinnedStopTarget: (target) => {
          pinnedStopTargetRef.current = target;
        },
        stopStream: chatSessionService.stopStream,
        abortLocalStream,
        onSessionGone,
        onStopError,
        onStopPersistedActionOutcome,
        queryClient,
      }),
    [
      currentSessionId,
      streamingMessageId,
      abortLocalStream,
      onStopError,
      onStopPersistedActionOutcome,
      queryClient,
      onSessionGone,
    ],
  );

  const stopMessage = useCallback(async () => {
    if (!streamingActionId && currentSessionId && streamingMessageId) {
      // The stream is persisted (session + assistant message known) but the
      // backend has not yet sent the control_frame carrying the action id. Hold
      // the intent instead of falling through to a local-only abort, which would
      // silently skip the backend /stop request/response contract.
      pendingActionIdWaitRef.current = { sessionId: currentSessionId, assistantMessageId: streamingMessageId };
      setStopState("stopping");
      return;
    }
    await runStop(streamingActionId);
  }, [currentSessionId, streamingMessageId, streamingActionId, runStop]);

  useEffect(() => {
    const pending = pendingActionIdWaitRef.current;
    if (!pending) return;
    if (pending.sessionId !== currentSessionId || pending.assistantMessageId !== streamingMessageId) {
      // Session switched (or the target stream unloaded) while waiting: this pending
      // intent no longer refers to what the user is looking at.
      pendingActionIdWaitRef.current = null;
      setStopState("idle");
      return;
    }
    if (streamingActionId) {
      pendingActionIdWaitRef.current = null;
      void runStop(streamingActionId);
      return;
    }
    if (!isLoading) {
      // The stream ended (error/terminal) before a control frame ever arrived: no
      // action id means the backend Stop API cannot be called, so this task does not
      // claim backend Stop completion. Hand off to the stream's own error/finalization
      // handling instead of reporting a false "stopped".
      pendingActionIdWaitRef.current = null;
      // biome-ignore lint/nursery/useReactCompiler: resolves a pending stop request once the stream reports its action id or ends
      setStopState("idle");
    }
  }, [currentSessionId, streamingMessageId, streamingActionId, isLoading, runStop]);

  const wasLoadingRef = useRef(isLoading);
  useEffect(() => {
    if (isLoading && !wasLoadingRef.current && stopState !== "idle") {
      resetStopState();
    }
    wasLoadingRef.current = isLoading;
  }, [isLoading, stopState, resetStopState]);

  const previousSessionIdRef = useRef(currentSessionId);
  useEffect(() => {
    const pinnedTarget = pinnedStopTargetRef.current;
    const sessionChanged = previousSessionIdRef.current !== currentSessionId;
    previousSessionIdRef.current = currentSessionId;
    if (!sessionChanged) return;
    // A stop-failed (or in-flight stop) pinned to the session being left must not
    // keep blocking Send in whatever session the user switches to next.
    if (stopState !== "idle" && (pinnedTarget === null || pinnedTarget.sessionId !== currentSessionId)) {
      resetStopState();
    }
  }, [currentSessionId, stopState, resetStopState]);

  return { stopState, stopMessage, resetStopState };
};
