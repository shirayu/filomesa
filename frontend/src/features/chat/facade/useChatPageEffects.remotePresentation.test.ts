import { renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  getExpectedSessionRevision,
  isSessionMutationGateClosed,
  resetChatSaveCoordinatorForTest,
  runPersistedSessionMutation,
  seedSessionRevisionForTest,
} from "@/features/chat/sessions/chatSaveCoordinator";
import { createSessionChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import { buildMessageId, buildSessionId, buildSessionRevision } from "@/test/utils/semantic-type-builders";
import { CHAT_SESSION_CHANGED_MUTATION, type ChatSessionChangedMutation } from "@/types/api/contracts.gen";
import { useChatPageEffects } from "./useChatPageEffects";
import {
  buildChatHistoryResponse,
  buildMessage,
  buildSessionResponse,
  createMockPendingRemotePresentation,
  createParams,
  type EffectParams,
  setupDomEffectTestEnv,
  teardownDomEffectTestEnv,
} from "./useChatPageEffects.testUtils";

const sessionId = buildSessionId("session-1");

const messages = [
  buildMessage("root", null, "user", "root"),
  buildMessage("child1", "root", "assistant", "old assistant"),
];
const remoteMessages = [
  ...messages,
  buildMessage("remote-question", "child1", "user", "remote question"),
  buildMessage("assistant-2", "remote-question", "assistant", "remote assistant answer"),
];
// An edit-and-resubmit-style sibling branch: the new user turn and its assistant reply share
// "root" as parent, exactly like the backend's edit-resubmit/continuation persistence (both
// reuse the superseded message's own parent, never the superseded message's id). The old leaf
// ("child1") is not an ancestor of the new leaf ("sibling-assistant"); a later `created_at` on
// the sibling branch makes it the unambiguous latest leaf (matching production, where the
// superseding branch is always created after the branch it supersedes).
const siblingRemoteMessages = [
  buildMessage("root", null, "user", "root"),
  buildMessage("child1", "root", "assistant", "old assistant"),
  { ...buildMessage("sibling-user", "root", "user", "edited prompt"), created_at: "2026-02-20T00:01:00Z" },
  {
    ...buildMessage("sibling-assistant", "sibling-user", "assistant", "edited answer"),
    created_at: "2026-02-20T00:01:01Z",
  },
];

const gatedParams = (overrides: Partial<EffectParams> = {}, isFollowing = true) => {
  const pendingRemotePresentation = createMockPendingRemotePresentation();
  return {
    params: createParams({
      isLoading: false,
      sessionId,
      currentSessionId: sessionId,
      activeMessageId: buildMessageId("child1"),
      historyData: buildChatHistoryResponse(
        buildSessionResponse(sessionId, { revision: buildSessionRevision(1) }),
        messages,
      ),
      isFollowingRef: { current: isFollowing },
      pendingRemotePresentation,
      ...overrides,
    }),
    pendingRemotePresentation,
  };
};

describe("useChatPageEffects - remote presentation safety gate", () => {
  beforeEach(() => {
    setupDomEffectTestEnv();
    resetChatSaveCoordinatorForTest();
  });

  afterEach(() => {
    teardownDomEffectTestEnv();
  });

  it("does not move the visible tree and produces a pending snapshot when a remote change arrives while the reading tab is not following the bottom", () => {
    const { params, pendingRemotePresentation } = gatedParams({}, false);
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });
    seedSessionRevisionForTest(sessionId, 1);
    vi.advanceTimersByTime(20);
    vi.mocked(params.loadChatHistory).mockClear();

    rerender({
      ...params,
      historyData: buildChatHistoryResponse(
        buildSessionResponse(sessionId, { revision: buildSessionRevision(2) }),
        remoteMessages,
      ),
    });
    vi.advanceTimersByTime(20);

    expect(params.loadChatHistory).not.toHaveBeenCalled();
    expect(pendingRemotePresentation.setPendingSnapshot).toHaveBeenCalledWith(
      expect.objectContaining({ sessionId, latestLeafId: buildMessageId("assistant-2") }),
    );
  });

  // Regression for the multi-tab stream-convergence/continue E2E failure
  // (test_multi_tab_stream_convergence.py, test_multi_tab_continue.py). A second tab opens a
  // session before it has any messages (empty visible tree), then the first tab's send/stop/edit
  // terminal lands as this tab's next settled snapshot while it is still following the bottom.
  // There is no prior reading position to protect, so this must auto-apply without a click,
  // matching the initial-hydration auto-apply expectation
  // instead of falling into the leaf-mismatch pending row of the safe case table.
  it("auto-applies the first real settled snapshot for a tab that opened an empty session, with no click required", () => {
    const pendingRemotePresentation = createMockPendingRemotePresentation();
    const params = createParams({
      isLoading: false,
      sessionId,
      currentSessionId: sessionId,
      allMessages: [],
      activeMessageId: null,
      historyData: buildChatHistoryResponse(buildSessionResponse(sessionId, { revision: buildSessionRevision(1) }), []),
      isFollowingRef: { current: true },
      pendingRemotePresentation,
    });
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });
    seedSessionRevisionForTest(sessionId, 1);
    vi.advanceTimersByTime(20);
    vi.mocked(params.loadChatHistory).mockClear();

    // The other tab's terminal now converges canonical history; this tab receives it as its next
    // settled snapshot while its own visible tree is still empty.
    rerender({
      ...params,
      historyData: buildChatHistoryResponse(
        buildSessionResponse(sessionId, { revision: buildSessionRevision(2) }),
        remoteMessages,
      ),
    });
    vi.advanceTimersByTime(20);

    expect(params.loadChatHistory).toHaveBeenCalledWith(remoteMessages, null);
    expect(pendingRemotePresentation.setPendingSnapshot).not.toHaveBeenCalled();
  });

  // Regression: a cross-tab graph hint and bottom-following state do not prove that replacing the
  // current branch is safe. Edit-and-resubmit and continuation create sibling branches, so this
  // settled snapshot must remain pending until the receiving tab explicitly applies it.
  it("keeps a sibling-branch settled snapshot pending for a following tab with a cross-tab graph hint", () => {
    const pendingRemotePresentation = createMockPendingRemotePresentation();
    const crossTabSessionChangeHintsRef: React.RefObject<Map<typeof sessionId, ChatSessionChangedMutation>> = {
      current: new Map(),
    };
    const params = createParams({
      isLoading: false,
      sessionId,
      currentSessionId: sessionId,
      allMessages: messages,
      activeMessageId: buildMessageId("child1"),
      historyData: buildChatHistoryResponse(
        buildSessionResponse(sessionId, { revision: buildSessionRevision(1) }),
        messages,
      ),
      isFollowingRef: { current: true },
      pendingRemotePresentation,
      crossTabSessionChangeHintsRef,
    });
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });
    seedSessionRevisionForTest(sessionId, 1);
    vi.advanceTimersByTime(20);
    vi.mocked(params.loadChatHistory).mockClear();

    // Another tab's edit-and-resubmit terminal recorded a graph-changing cross-tab hint for this
    // session before this tab's next settled snapshot arrives.
    crossTabSessionChangeHintsRef.current.set(sessionId, CHAT_SESSION_CHANGED_MUTATION.SAVED);
    rerender({
      ...params,
      historyData: {
        ...buildChatHistoryResponse(
          buildSessionResponse(sessionId, { revision: buildSessionRevision(2) }),
          siblingRemoteMessages,
        ),
        // Runtime reconciliation records the selected leaf for the mutation that another tab
        // completed. That terminal metadata must not make this tab treat a remote event as its
        // own terminal apply.
        runtime_reconciliation_reason: "mutation-completion",
        runtime_history: {
          ...buildChatHistoryResponse(
            buildSessionResponse(sessionId, { revision: buildSessionRevision(2) }),
            siblingRemoteMessages,
          ).runtime_history,
          selection: { kind: "selected-leaf" as const, message_id: buildMessageId("sibling-assistant") },
        },
      },
    });
    vi.advanceTimersByTime(20);

    expect(params.loadChatHistory).not.toHaveBeenCalled();
    expect(pendingRemotePresentation.setPendingSnapshot).toHaveBeenCalledWith(
      expect.objectContaining({ sessionId, latestLeafId: buildMessageId("sibling-assistant") }),
    );
    expect(getExpectedSessionRevision(sessionId)).toBe(buildSessionRevision(1));
    expect(isSessionMutationGateClosed(sessionId)).toBe(false);
  });

  // Without a recorded cross-tab graph-mutation hint, a sibling-branch leaf mismatch still gates
  // to pending exactly as before: the exemption never applies just because the leaf mismatches.
  it("still produces a pending snapshot for a sibling-branch leaf mismatch when no cross-tab graph hint is recorded", () => {
    const { params, pendingRemotePresentation } = gatedParams(
      {
        allMessages: messages,
        activeMessageId: buildMessageId("child1"),
        historyData: buildChatHistoryResponse(
          buildSessionResponse(sessionId, { revision: buildSessionRevision(1) }),
          messages,
        ),
      },
      true,
    );
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });
    seedSessionRevisionForTest(sessionId, 1);
    vi.advanceTimersByTime(20);
    vi.mocked(params.loadChatHistory).mockClear();

    rerender({
      ...params,
      historyData: buildChatHistoryResponse(
        buildSessionResponse(sessionId, { revision: buildSessionRevision(2) }),
        siblingRemoteMessages,
      ),
    });
    vi.advanceTimersByTime(20);

    expect(params.loadChatHistory).not.toHaveBeenCalled();
    expect(pendingRemotePresentation.setPendingSnapshot).toHaveBeenCalledWith(
      expect.objectContaining({ sessionId, latestLeafId: buildMessageId("sibling-assistant") }),
    );
  });

  it("keeps a settled response with missing generation entirely non-effect", () => {
    const { params, pendingRemotePresentation } = gatedParams({}, false);
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });
    seedSessionRevisionForTest(sessionId, 1);
    vi.advanceTimersByTime(20);
    vi.mocked(params.loadChatHistory).mockClear();
    vi.mocked(pendingRemotePresentation.setPendingSnapshot).mockClear();

    const invalidHistory = buildChatHistoryResponse(
      buildSessionResponse(sessionId, { revision: buildSessionRevision(2) }),
      remoteMessages,
    );
    Reflect.deleteProperty(invalidHistory.runtime_history, "settlement_generation");

    rerender({
      ...params,
      historyData: invalidHistory,
    });
    vi.advanceTimersByTime(20);

    expect(params.loadChatHistory).not.toHaveBeenCalled();
    expect(pendingRemotePresentation.setPendingSnapshot).not.toHaveBeenCalled();
    expect(getExpectedSessionRevision(sessionId)).toBe(buildSessionRevision(1));
    expect(isSessionMutationGateClosed(sessionId)).toBe(false);
  });

  it("loads a new session's first history instead of gating it with the previous session's state", () => {
    const sessionA = buildSessionId("session-a");
    const sessionB = buildSessionId("session-b");
    const sessionAMessages = [
      buildMessage("session-a-root", null, "user", "session A root"),
      buildMessage("session-a-child", "session-a-root", "assistant", "session A child"),
    ];
    const sessionBMessages = [
      buildMessage("session-b-root", null, "user", "session B root"),
      buildMessage("session-b-child", "session-b-root", "assistant", "session B child"),
    ];
    const pendingRemotePresentation = createMockPendingRemotePresentation();
    const params = createParams({
      isLoading: false,
      sessionId: sessionA,
      currentSessionId: sessionA,
      activeMessageId: buildMessageId("session-a-child"),
      historyData: buildChatHistoryResponse(
        buildSessionResponse(sessionA, { revision: buildSessionRevision(1) }),
        sessionAMessages,
      ),
      isFollowingRef: { current: true },
      pendingRemotePresentation,
    });
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    vi.advanceTimersByTime(20);
    vi.mocked(params.loadChatHistory).mockClear();
    vi.mocked(pendingRemotePresentation.setPendingSnapshot).mockClear();

    rerender({
      ...params,
      sessionId: sessionB,
      currentSessionId: sessionB,
      // Keep the old active id to exercise the branch that would incorrectly become pending.
      activeMessageId: buildMessageId("session-a-child"),
      historyData: buildChatHistoryResponse(
        buildSessionResponse(sessionB, { revision: buildSessionRevision(1) }),
        sessionBMessages,
      ),
    });
    vi.advanceTimersByTime(20);

    expect(params.loadChatHistory).toHaveBeenCalledWith(sessionBMessages, null);
    expect(pendingRemotePresentation.setPendingSnapshot).not.toHaveBeenCalled();
  });

  describe("safety pre-gate non-effect (independent per unsafe reason)", () => {
    it("in-flight stream: does not apply (visible tree and revision are non-effect)", () => {
      const { params } = gatedParams({ isLoading: true, allMessages: [] });
      const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
        initialProps: { ...params, isLoading: false },
      });
      seedSessionRevisionForTest(sessionId, 1);
      vi.advanceTimersByTime(20);
      vi.mocked(params.loadChatHistory).mockClear();

      rerender({
        ...params,
        isLoading: true,
        historyData: buildChatHistoryResponse(
          buildSessionResponse(sessionId, { revision: buildSessionRevision(2) }),
          remoteMessages,
        ),
      });
      vi.advanceTimersByTime(20);

      // The in-flight-stream guard skips sync entirely for this window (see
      // syncSessionHistoryState), independently satisfying the non-effect requirement without
      // going through the presentation gate for this specific case.
      expect(params.loadChatHistory).not.toHaveBeenCalled();
      expect(getExpectedSessionRevision(sessionId)).toBe(1);
    });

    it("does not replace optimistic messages when a stream starts before initial history sync", () => {
      const { params } = gatedParams({ isLoading: true, allMessages: [] });
      const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
        initialProps: params,
      });

      vi.advanceTimersByTime(20);
      expect(params.loadChatHistory).not.toHaveBeenCalled();

      rerender({ ...params, isLoading: false });
      vi.advanceTimersByTime(20);
      expect(params.loadChatHistory).toHaveBeenCalledWith(params.historyData?.runtime_history.messages, null);
    });

    it("in-flight persisted mutation: does not apply and produces a pending snapshot", async () => {
      const { params, pendingRemotePresentation } = gatedParams();
      const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
        initialProps: params,
      });
      seedSessionRevisionForTest(sessionId, 1);
      vi.advanceTimersByTime(20);
      vi.mocked(params.loadChatHistory).mockClear();

      let releaseMutation: () => void = () => undefined;
      const mutationPromise = new Promise<void>((resolve) => {
        releaseMutation = resolve;
      });
      const mutation = runPersistedSessionMutation(sessionId, async () => {
        rerender({
          ...params,
          historyData: buildChatHistoryResponse(
            buildSessionResponse(sessionId, { revision: buildSessionRevision(2) }),
            remoteMessages,
          ),
        });
        vi.advanceTimersByTime(20);
        expect(params.loadChatHistory).not.toHaveBeenCalled();
        expect(pendingRemotePresentation.setPendingSnapshot).toHaveBeenCalled();
        await mutationPromise;
      });
      releaseMutation();
      await mutation;
    });

    it("dirty-optimistic: does not apply (visible tree is non-effect)", () => {
      const boundaryKey = createSessionChatBoundaryKey(sessionId);
      const dirtySaveBoundaryKeyRef: { current: typeof boundaryKey | null } = { current: null };
      const { params } = gatedParams({ dirtySaveBoundaryKeyRef });
      const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
        initialProps: params,
      });
      seedSessionRevisionForTest(sessionId, 1);
      vi.advanceTimersByTime(20);
      vi.mocked(params.loadChatHistory).mockClear();

      dirtySaveBoundaryKeyRef.current = boundaryKey;
      rerender({
        ...params,
        historyData: buildChatHistoryResponse(
          buildSessionResponse(sessionId, { revision: buildSessionRevision(2) }),
          remoteMessages,
        ),
      });
      vi.advanceTimersByTime(20);

      // shouldPreserveDirtySaveState's own boundary-key check short-circuits sync entirely for
      // this window, independently satisfying the non-effect requirement without going through
      // the presentation gate for this specific case.
      expect(params.loadChatHistory).not.toHaveBeenCalled();
    });

    it("just-finished-awaiting-reconciliation: a remote change arriving right after this tab's own stream completes does not apply and produces a pending snapshot", () => {
      const { params, pendingRemotePresentation } = gatedParams({ isLoading: true });
      const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
        initialProps: params,
      });
      seedSessionRevisionForTest(sessionId, 1);
      vi.advanceTimersByTime(20);
      vi.mocked(params.loadChatHistory).mockClear();

      // Stream completes (isLoading true -> false) with no new historyData yet.
      rerender({ ...params, isLoading: false });
      vi.advanceTimersByTime(20);
      vi.mocked(params.loadChatHistory).mockClear();

      // A remote change's settled snapshot arrives in the same just-finished window, before this
      // tab's own terminal reconciliation (which would have cleared the window) has landed.
      rerender({
        ...params,
        isLoading: false,
        historyData: buildChatHistoryResponse(
          buildSessionResponse(sessionId, { revision: buildSessionRevision(2) }),
          remoteMessages,
        ),
      });
      vi.advanceTimersByTime(20);

      expect(params.loadChatHistory).not.toHaveBeenCalled();
      expect(pendingRemotePresentation.setPendingSnapshot).toHaveBeenCalled();
    });
  });

  it("does not close or reopen the persisted mutation gate as a side effect of producing a pending snapshot", () => {
    const { params } = gatedParams({}, false);
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });
    seedSessionRevisionForTest(sessionId, 1);
    vi.advanceTimersByTime(20);

    expect(isSessionMutationGateClosed(sessionId)).toBe(false);

    rerender({
      ...params,
      historyData: buildChatHistoryResponse(
        buildSessionResponse(sessionId, { revision: buildSessionRevision(2) }),
        remoteMessages,
      ),
    });
    vi.advanceTimersByTime(20);

    expect(isSessionMutationGateClosed(sessionId)).toBe(false);
  });
});
