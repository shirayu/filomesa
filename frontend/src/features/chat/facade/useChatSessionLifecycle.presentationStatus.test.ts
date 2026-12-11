import { act, renderHook } from "@testing-library/react";
import { useRef, useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { buildSessionId, buildSessionRevision } from "@/test/utils/semantic-type-builders";
import { createRemotePresentationIdentity, REMOTE_PRESENTATION_PROVENANCE } from "./remotePresentationContract";
import { createSessionIdentityState, type SessionIdentityState } from "./useChatPageEffects.helpers";
import type { SessionHistorySyncMark } from "./useChatPageEffects.sessionHistory";
import { sessionSyncMark } from "./useChatPageEffects.sessionHistory.presentationGate";
import { commitSessionHistorySyncMark } from "./useChatPageEffects.sessionHistory.syncMark";
import { buildChatHistoryResponse } from "./useChatPageEffects.testUtils";
import {
  CHAT_SESSION_PRESENTATION_STATUS,
  deriveChatSessionPresentationStatus,
  useChatSessionPresentationStatus,
  useSwitchIndicatorVisible,
} from "./useChatSessionLifecycle.presentationStatus";

describe("deriveChatSessionPresentationStatus", () => {
  it("is ready for temp mode without waiting on server history", () => {
    const status = deriveChatSessionPresentationStatus({
      isTempMode: true,
      sessionId: undefined,
      historyData: undefined,
      historyError: null,
      syncMarkSnapshot: null,
      isPromotePending: false,
    });

    expect(status).toBe(CHAT_SESSION_PRESENTATION_STATUS.ready);
  });

  it("is ready when there is no requested session and not temp mode, since the history query is disabled", () => {
    // useChatPageState.ts disables useChatHistory (`isTempMode ? null : sessionId || null`) whenever
    // there is no session id, temp mode or not; a disabled query never reports loading, so this state
    // has nothing to wait for and must not schedule a switch overlay.
    const status = deriveChatSessionPresentationStatus({
      isTempMode: false,
      sessionId: undefined,
      historyData: undefined,
      historyError: null,
      syncMarkSnapshot: null,
      isPromotePending: false,
    });

    expect(status).toBe(CHAT_SESSION_PRESENTATION_STATUS.ready);
  });

  it("is loading on cache-miss session switch before any settled history has applied", () => {
    const sessionId = buildSessionId("session-1");
    const status = deriveChatSessionPresentationStatus({
      isTempMode: false,
      sessionId,
      historyData: undefined,
      historyError: null,
      syncMarkSnapshot: null,
      isPromotePending: false,
    });

    expect(status).toBe(CHAT_SESSION_PRESENTATION_STATUS.loading);
  });

  it("stays loading while settled history is present but not yet applied to the visible tree", () => {
    const sessionId = buildSessionId("session-1");
    const historyData = buildChatHistoryResponse({ id: sessionId, revision: buildSessionRevision(2) }, []);

    const status = deriveChatSessionPresentationStatus({
      isTempMode: false,
      sessionId,
      historyData,
      historyError: null,
      syncMarkSnapshot: null,
      isPromotePending: false,
    });

    expect(status).toBe(CHAT_SESSION_PRESENTATION_STATUS.loading);
  });

  it("stays loading when the applied sync mark belongs to a previous session (switch in progress)", () => {
    const previousSessionId = buildSessionId("session-old");
    const nextSessionId = buildSessionId("session-new");
    const historyData = buildChatHistoryResponse({ id: nextSessionId, revision: buildSessionRevision(1) }, []);

    const status = deriveChatSessionPresentationStatus({
      isTempMode: false,
      sessionId: nextSessionId,
      historyData,
      historyError: null,
      syncMarkSnapshot: {
        kind: "session",
        sessionId: previousSessionId,
        identity: createRemotePresentationIdentity(
          buildChatHistoryResponse({ id: previousSessionId }, []).runtime_history,
        ),
        provenance: "local-proven",
      },
      isPromotePending: false,
    });

    expect(status).toBe(CHAT_SESSION_PRESENTATION_STATUS.loading);
  });

  it("is ready once the applied sync mark matches the requested session's settled revision", () => {
    const sessionId = buildSessionId("session-1");
    const revision = buildSessionRevision(3);
    const historyData = buildChatHistoryResponse({ id: sessionId, revision }, []);
    const status = deriveChatSessionPresentationStatus({
      isTempMode: false,
      sessionId,
      historyData,
      historyError: null,
      syncMarkSnapshot: sessionSyncMark(
        sessionId,
        createRemotePresentationIdentity(historyData.runtime_history),
        REMOTE_PRESENTATION_PROVENANCE.initial,
      ),
      isPromotePending: false,
    });

    expect(status).toBe(CHAT_SESSION_PRESENTATION_STATUS.ready);
  });

  it("is ready when a stale-revision mark for the same session is being held back by the pending-remote-presentation gate", () => {
    // A remote update can advance the fetched historyData revision while the presentation safety
    // gate intentionally withholds applying it (see useChatPendingRemotePresentation). That is a
    // stable "pending update" state for this session, not a session switch in progress: the message
    // area must not show a switch overlay over the pending-apply affordance.
    const sessionId = buildSessionId("session-1");
    const historyData = buildChatHistoryResponse({ id: sessionId, revision: buildSessionRevision(5) }, []);

    const status = deriveChatSessionPresentationStatus({
      isTempMode: false,
      sessionId,
      historyData,
      historyError: null,
      syncMarkSnapshot: sessionSyncMark(
        sessionId,
        createRemotePresentationIdentity(
          buildChatHistoryResponse({ id: sessionId, revision: buildSessionRevision(4) }, []).runtime_history,
        ),
        REMOTE_PRESENTATION_PROVENANCE["local-proven"],
      ),
      isPromotePending: false,
    });

    expect(status).toBe(CHAT_SESSION_PRESENTATION_STATUS.ready);
  });

  it("does not require settlement_generation-free matching: missing generation keeps loading, not ready", () => {
    const sessionId = buildSessionId("session-1");
    const revision = buildSessionRevision(1);
    const historyData = buildChatHistoryResponse({ id: sessionId, revision }, []);
    Reflect.deleteProperty(historyData.runtime_history, "settlement_generation");

    const status = deriveChatSessionPresentationStatus({
      isTempMode: false,
      sessionId,
      historyData,
      historyError: null,
      syncMarkSnapshot: null,
      isPromotePending: false,
    });

    expect(status).toBe(CHAT_SESSION_PRESENTATION_STATUS.loading);
  });

  it("surfaces error once history fetch fails and no applied identity can satisfy readiness", () => {
    const sessionId = buildSessionId("session-1");
    const status = deriveChatSessionPresentationStatus({
      isTempMode: false,
      sessionId,
      historyData: undefined,
      historyError: new Error("network down"),
      syncMarkSnapshot: null,
      isPromotePending: false,
    });

    expect(status).toBe(CHAT_SESSION_PRESENTATION_STATUS.error);
  });

  it("prefers ready over error when a prior applied identity already satisfies the current session", () => {
    const sessionId = buildSessionId("session-1");
    const revision = buildSessionRevision(1);
    const historyData = buildChatHistoryResponse({ id: sessionId, revision }, []);
    const status = deriveChatSessionPresentationStatus({
      isTempMode: false,
      sessionId,
      historyData,
      historyError: new Error("stale refetch failed"),
      syncMarkSnapshot: sessionSyncMark(
        sessionId,
        createRemotePresentationIdentity(historyData.runtime_history),
        REMOTE_PRESENTATION_PROVENANCE["local-proven"],
      ),
      isPromotePending: false,
    });

    expect(status).toBe(CHAT_SESSION_PRESENTATION_STATUS.ready);
  });

  it("stays ready during a promote episode even though no sync mark for the new id exists yet (regression: first-save-autosave-flicker)", () => {
    // undefined -> id promote: historyStateSessionIdRef resets lastSyncedSessionKeyRef to null the
    // instant the new id is observed (see useChatPageEffects.session.ts), so without the promote
    // exemption this would fall through to `loading` and show the switch overlay for one frame.
    const promotedSessionId = buildSessionId("session-new");

    const status = deriveChatSessionPresentationStatus({
      isTempMode: false,
      sessionId: promotedSessionId,
      historyData: undefined,
      historyError: null,
      syncMarkSnapshot: null,
      isPromotePending: true,
    });

    expect(status).toBe(CHAT_SESSION_PRESENTATION_STATUS.ready);
  });

  it("recognizes promote on the first render after session id assignment, before the session effect runs", () => {
    const promotedSessionId = buildSessionId("session-new");
    const sessionIdentityStateRef: React.RefObject<SessionIdentityState> = {
      current: createSessionIdentityState(undefined),
    };
    const initialProps: { sessionId: typeof promotedSessionId | undefined } = { sessionId: undefined };

    const { result, rerender } = renderHook(
      ({ sessionId }: { sessionId: typeof promotedSessionId | undefined }) =>
        useChatSessionPresentationStatus({
          sessionId,
          isTempMode: false,
          historyData: undefined,
          historyError: null,
          syncMarkSnapshot: null,
          sessionIdentityStateRef,
        }),
      { initialProps },
    );

    rerender({ sessionId: promotedSessionId });

    expect(result.current).toBe(CHAT_SESSION_PRESENTATION_STATUS.ready);
    expect(sessionIdentityStateRef.current.promotingSessionId).toBeUndefined();
  });

  it("keeps a genuine known-session switch loading on its first render", () => {
    const previousSessionId = buildSessionId("session-old");
    const nextSessionId = buildSessionId("session-new");
    const sessionIdentityStateRef: React.RefObject<SessionIdentityState> = {
      current: createSessionIdentityState(previousSessionId),
    };
    const { result } = renderHook(() =>
      useChatSessionPresentationStatus({
        sessionId: nextSessionId,
        isTempMode: false,
        historyData: undefined,
        historyError: null,
        syncMarkSnapshot: null,
        sessionIdentityStateRef,
      }),
    );

    expect(result.current).toBe(CHAT_SESSION_PRESENTATION_STATUS.loading);
  });

  it("stays ready through the rAF apply gap during promote, before the new session's sync mark lands", () => {
    const promotedSessionId = buildSessionId("session-new");
    const historyData = buildChatHistoryResponse({ id: promotedSessionId, revision: buildSessionRevision(1) }, []);

    const status = deriveChatSessionPresentationStatus({
      isTempMode: false,
      sessionId: promotedSessionId,
      historyData,
      historyError: null,
      // Settled history has arrived but has not been applied to the visible tree yet (no sync mark).
      syncMarkSnapshot: null,
      isPromotePending: true,
    });

    expect(status).toBe(CHAT_SESSION_PRESENTATION_STATUS.ready);
  });

  it("does not hide a genuine history error behind an unresolved promote episode", () => {
    const promotedSessionId = buildSessionId("session-new");

    const status = deriveChatSessionPresentationStatus({
      isTempMode: false,
      sessionId: promotedSessionId,
      historyData: undefined,
      historyError: new Error("network down"),
      syncMarkSnapshot: null,
      isPromotePending: true,
    });

    expect(status).toBe(CHAT_SESSION_PRESENTATION_STATUS.error);
  });

  it("still resolves ready via the normal applied-sync-mark path once promote settles, independent of isPromotePending", () => {
    const promotedSessionId = buildSessionId("session-new");
    const revision = buildSessionRevision(1);
    const historyData = buildChatHistoryResponse({ id: promotedSessionId, revision }, []);
    const status = deriveChatSessionPresentationStatus({
      isTempMode: false,
      sessionId: promotedSessionId,
      historyData,
      historyError: null,
      syncMarkSnapshot: sessionSyncMark(
        promotedSessionId,
        createRemotePresentationIdentity(historyData.runtime_history),
        REMOTE_PRESENTATION_PROVENANCE["local-proven"],
      ),
      isPromotePending: false,
    });

    expect(status).toBe(CHAT_SESSION_PRESENTATION_STATUS.ready);
  });

  it("reports ready as soon as the applied sync mark is observed", () => {
    const sessionId = buildSessionId("session-1");
    const historyData = buildChatHistoryResponse({ id: sessionId, revision: buildSessionRevision(1) }, []);
    const appliedMark = sessionSyncMark(
      sessionId,
      createRemotePresentationIdentity(historyData.runtime_history),
      REMOTE_PRESENTATION_PROVENANCE.initial,
    );
    const sessionIdentityStateRef: React.RefObject<SessionIdentityState> = {
      current: createSessionIdentityState(sessionId),
    };
    const { result } = renderHook(() => {
      const [syncMarkSnapshot, setSyncMarkSnapshot] = useState<SessionHistorySyncMark | null>(null);
      const lastSyncedSessionKeyRef = useRef<SessionHistorySyncMark | null>(null);
      const status = useChatSessionPresentationStatus({
        sessionId,
        isTempMode: false,
        historyData,
        historyError: null,
        syncMarkSnapshot,
        sessionIdentityStateRef,
      });
      return {
        commitSyncMark: (mark: SessionHistorySyncMark | null) =>
          commitSessionHistorySyncMark(lastSyncedSessionKeyRef, mark, setSyncMarkSnapshot),
        status,
      };
    });

    expect(result.current.status).toBe(CHAT_SESSION_PRESENTATION_STATUS.loading);
    act(() => {
      result.current.commitSyncMark(appliedMark);
    });

    expect(result.current.status).toBe(CHAT_SESSION_PRESENTATION_STATUS.ready);
  });
});

describe("useSwitchIndicatorVisible", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("never reveals the text for a cache hit, since isFetching stays false throughout", () => {
    const { result, rerender } = renderHook<boolean, { isFetching: boolean }>(
      ({ isFetching }) => useSwitchIndicatorVisible(isFetching),
      { initialProps: { isFetching: false } },
    );

    expect(result.current).toBe(false);

    act(() => {
      vi.advanceTimersByTime(1000);
    });
    expect(result.current).toBe(false);

    rerender({ isFetching: false });
    expect(result.current).toBe(false);
  });

  it("does not reveal the text for a fetch that resolves before the reveal delay elapses", () => {
    const { result, rerender } = renderHook<boolean, { isFetching: boolean }>(
      ({ isFetching }) => useSwitchIndicatorVisible(isFetching),
      { initialProps: { isFetching: true } },
    );

    expect(result.current).toBe(false);

    act(() => {
      vi.advanceTimersByTime(50);
    });
    expect(result.current).toBe(false);

    rerender({ isFetching: false });
    act(() => {
      vi.advanceTimersByTime(1000);
    });
    expect(result.current).toBe(false);
  });

  it("reveals the text once a real fetch has persisted past the reveal delay", () => {
    const { result } = renderHook(() => useSwitchIndicatorVisible(true));

    expect(result.current).toBe(false);

    act(() => {
      vi.advanceTimersByTime(200);
    });

    expect(result.current).toBe(true);
  });

  it("hides the text immediately once fetching finishes, even mid-delay", () => {
    const { result, rerender } = renderHook<boolean, { isFetching: boolean }>(
      ({ isFetching }) => useSwitchIndicatorVisible(isFetching),
      { initialProps: { isFetching: true } },
    );

    act(() => {
      vi.advanceTimersByTime(200);
    });
    expect(result.current).toBe(true);

    rerender({ isFetching: false });
    expect(result.current).toBe(false);
  });
});
