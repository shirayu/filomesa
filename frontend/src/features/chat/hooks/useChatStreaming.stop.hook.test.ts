import { QueryClient } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  buildActionId,
  buildMessageId,
  buildSessionId,
  buildSettlementGeneration,
} from "@/test/utils/semantic-type-builders";
import type { ActionId, MessageId, SessionId } from "@/types/semantic-types.gen";
import { trustedSessionRevision } from "@/types/semantic-types.gen";
import { useStopStreamState } from "./useChatStreaming.stop.hook";

vi.mock("@/features/chat/sessions/chatSessionService", () => ({
  chatSessionService: {
    stopStream: vi.fn(),
  },
}));

import { chatSessionService } from "@/features/chat/sessions/chatSessionService";

const sessionA: SessionId = buildSessionId("session-a");
const sessionB: SessionId = buildSessionId("session-b");
const assistantA: MessageId = buildMessageId("assistant-a");
const actionA: ActionId = buildActionId("action-a");

describe("useStopStreamState", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  const renderStopState = (
    initialSessionId: SessionId | undefined,
    onSessionGone: (sessionId: SessionId) => void = vi.fn(),
  ) => {
    const abortLocalStream = vi.fn();
    const onStopError = vi.fn();
    const queryClient = new QueryClient();
    vi.spyOn(queryClient, "refetchQueries").mockResolvedValue();
    const hook = renderHook(
      ({ currentSessionId, isLoading }: { currentSessionId: SessionId | undefined; isLoading: boolean }) =>
        useStopStreamState({
          currentSessionId,
          streamingMessageId: assistantA,
          streamingActionId: actionA,
          isLoading,
          abortLocalStream,
          onSessionGone,
          onStopError,
          queryClient,
        }),
      { initialProps: { currentSessionId: initialSessionId, isLoading: false } },
    );
    return { ...hook, abortLocalStream, onSessionGone, onStopError, queryClient };
  };

  interface StopStateWithActionIdProps {
    currentSessionId: SessionId | undefined;
    streamingActionId: ActionId | null;
    isLoading: boolean;
  }

  const renderStopStateWithActionId = () => {
    const abortLocalStream = vi.fn();
    const onSessionGone = vi.fn();
    const onStopError = vi.fn();
    const queryClient = new QueryClient();
    vi.spyOn(queryClient, "refetchQueries").mockResolvedValue();
    const initialProps: StopStateWithActionIdProps = {
      currentSessionId: sessionA,
      streamingActionId: null,
      isLoading: true,
    };
    const hook = renderHook(
      ({ currentSessionId, streamingActionId, isLoading }: StopStateWithActionIdProps) =>
        useStopStreamState({
          currentSessionId,
          streamingMessageId: assistantA,
          streamingActionId,
          isLoading,
          abortLocalStream,
          onSessionGone,
          onStopError,
          queryClient,
        }),
      { initialProps },
    );
    return { ...hook, abortLocalStream, onSessionGone, onStopError, queryClient };
  };

  it("forwards terminal-session-deleted through the required departure callback", async () => {
    const onSessionGone = vi.fn();
    vi.mocked(chatSessionService.stopStream).mockResolvedValue({
      status: "terminal-session-deleted",
      session_id: sessionA,
    });
    const { result } = renderStopState(sessionA, onSessionGone);

    await act(async () => {
      await result.current.stopMessage();
    });

    expect(onSessionGone).toHaveBeenCalledWith(sessionA);
    expect(result.current.stopState).toBe("stopping");
  });

  it("stays stop-failed for retries within the same session", async () => {
    // Baseline: switching sessions is what must trigger the reset, not the mere
    // passage of time/rerenders while the session is unchanged.
    vi.mocked(chatSessionService.stopStream).mockRejectedValue(new Error("stop failed"));
    const { result, rerender } = renderStopState(sessionA);

    await act(async () => {
      await result.current.stopMessage();
    });
    expect(result.current.stopState).toBe("stop-failed");

    rerender({ currentSessionId: sessionA, isLoading: false });
    expect(result.current.stopState).toBe("stop-failed");
  });

  it("resets stopState and pinned target when the session changes after a failed stop", async () => {
    // Regression: a stop-failed state pinned to session A must not keep Send
    // blocked in session B, and must not let a Stop-button click in session B
    // retry against session A's stale target.
    vi.mocked(chatSessionService.stopStream).mockRejectedValue(new Error("stop failed"));
    const { result, rerender } = renderStopState(sessionA);

    await act(async () => {
      await result.current.stopMessage();
    });
    expect(result.current.stopState).toBe("stop-failed");

    rerender({ currentSessionId: sessionB, isLoading: false });

    expect(result.current.stopState).toBe("idle");
  });

  it("does not reset on a session change while stopState is already idle", async () => {
    const { result, rerender } = renderStopState(sessionA);
    expect(result.current.stopState).toBe("idle");

    rerender({ currentSessionId: sessionB, isLoading: false });

    expect(result.current.stopState).toBe("idle");
  });

  it("resets stopState via resetStopState even without a session change (clearChat path)", async () => {
    vi.mocked(chatSessionService.stopStream).mockRejectedValue(new Error("stop failed"));
    const { result } = renderStopState(sessionA);

    await act(async () => {
      await result.current.stopMessage();
    });
    expect(result.current.stopState).toBe("stop-failed");

    act(() => {
      result.current.resetStopState();
    });

    expect(result.current.stopState).toBe("idle");
  });

  it("waits for a late control-frame action id instead of falling back to local abort", async () => {
    // Regression: Stop is pressed before the backend control_frame (carrying action_id)
    // has arrived. streamingActionId is still null at click time, so runStopMessage's
    // target computation used to fall through to the "no persisted stream" branch and
    // call abortLocalStream() directly, skipping the backend /stop contract entirely.
    vi.mocked(chatSessionService.stopStream).mockResolvedValue({
      status: "terminal-complete",
      action_id: actionA,
      action_kind: "send",
      session_id: sessionA,
      revision: trustedSessionRevision(3),
      settlement_generation: buildSettlementGeneration(1),
      selection_kind: "selected-leaf",
      selected_message_id: assistantA,
      terminal_result: { status: "persisted", partial: true },
    });
    const { result, rerender, abortLocalStream } = renderStopStateWithActionId();

    await act(async () => {
      void result.current.stopMessage();
    });

    // Action id has not arrived yet: must not have aborted locally, and must be
    // holding a pending intent rather than idle.
    expect(abortLocalStream).not.toHaveBeenCalled();
    expect(chatSessionService.stopStream).not.toHaveBeenCalled();
    expect(result.current.stopState).toBe("stopping");

    // The control frame now arrives and the stream owner reports the action id.
    await act(async () => {
      rerender({ currentSessionId: sessionA, streamingActionId: actionA, isLoading: true });
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(chatSessionService.stopStream).toHaveBeenCalledWith(sessionA, assistantA, actionA);
    expect(abortLocalStream).toHaveBeenCalledTimes(1);
    expect(result.current.stopState).toBe("stopped");
  });

  it("discards the pending stop intent without calling stopStream if the session changes first", async () => {
    const { result, rerender, abortLocalStream } = renderStopStateWithActionId();

    await act(async () => {
      void result.current.stopMessage();
    });
    expect(result.current.stopState).toBe("stopping");

    act(() => {
      rerender({ currentSessionId: sessionB, streamingActionId: null, isLoading: true });
    });

    expect(result.current.stopState).toBe("idle");

    act(() => {
      rerender({ currentSessionId: sessionB, streamingActionId: actionA, isLoading: true });
    });

    expect(chatSessionService.stopStream).not.toHaveBeenCalled();
    expect(abortLocalStream).not.toHaveBeenCalled();
  });

  it("discards the pending stop intent without a false stopped state if the stream terminates first", async () => {
    const { result, rerender, abortLocalStream } = renderStopStateWithActionId();

    await act(async () => {
      void result.current.stopMessage();
    });
    expect(result.current.stopState).toBe("stopping");

    // Stream ends (error/terminal) before a control frame ever arrives.
    act(() => {
      rerender({ currentSessionId: sessionA, streamingActionId: null, isLoading: false });
    });

    expect(chatSessionService.stopStream).not.toHaveBeenCalled();
    expect(abortLocalStream).not.toHaveBeenCalled();
    expect(result.current.stopState).toBe("idle");
  });
});
