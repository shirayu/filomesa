import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { renderDiscardableHook } from "@/test/utils/discarded-render";
import {
  buildMessageId,
  buildSessionId,
  buildSessionRevision,
  buildSettlementGeneration,
} from "@/test/utils/semantic-type-builders";
import type { PendingRemotePresentationSnapshot } from "./pendingRemotePresentationState";
import { REMOTE_PRESENTATION_PROVENANCE } from "./remotePresentationContract";
import { useChatPendingRemotePresentation } from "./useChatPendingRemotePresentation";

const sessionId = buildSessionId("session-1");

describe("useChatPendingRemotePresentation - session/self clear matrix", () => {
  const otherSessionId = buildSessionId("session-2");
  const snapshot = (overrides: Partial<PendingRemotePresentationSnapshot> = {}): PendingRemotePresentationSnapshot => ({
    sessionId,
    identity: {
      session: sessionId,
      revision: buildSessionRevision(2),
      settlementGeneration: buildSettlementGeneration(2),
      selection: { kind: "selected-leaf", message_id: buildMessageId("child1") },
    },
    latestLeafId: buildMessageId("child1"),
    provenance: REMOTE_PRESENTATION_PROVENANCE.unknown,
    displayHint: { kind: "generic" as const },
    ...overrides,
  });

  it("clears the pending snapshot when the session switches away", () => {
    const { result, rerender } = renderHook(
      ({ id }: { id: typeof sessionId | undefined }) => useChatPendingRemotePresentation({ sessionId: id }),
      {
        initialProps: { id: sessionId },
      },
    );

    act(() => {
      result.current.setPendingSnapshot(snapshot());
    });
    expect(result.current.pendingSnapshot).not.toBeNull();

    rerender({ id: otherSessionId });

    expect(result.current.pendingSnapshot).toBeNull();
  });

  it("accepts local partial provenance and rejects accepted-apply provenance", () => {
    const { result } = renderHook(() => useChatPendingRemotePresentation({ sessionId }));

    act(() => {
      result.current.setPendingSnapshot({
        ...snapshot(),
        provenance: REMOTE_PRESENTATION_PROVENANCE["local-proven"],
      });
    });
    expect(result.current.pendingSnapshot?.provenance).toBe(REMOTE_PRESENTATION_PROVENANCE["local-proven"]);

    act(() => {
      result.current.setPendingSnapshot({
        ...snapshot(),
        provenance: REMOTE_PRESENTATION_PROVENANCE["accepted-apply"],
      });
    });
    expect(result.current.pendingSnapshot?.provenance).toBe(REMOTE_PRESENTATION_PROVENANCE["local-proven"]);
  });

  it("does not reset the converged-duplicate guard on an undefined -> id promote (unlike a real session switch)", () => {
    // A "switch" transition resets lastConvergedSyncKeyRef, so a late duplicate of a
    // previously-converged syncKey could (in principle) be re-accepted for a genuinely new
    // session identity. A "promote" (undefined -> id, first-save assignment) is not a switch away
    // from another session's pending update, so it must leave that guard untouched too.
    const { result, rerender } = renderHook<
      ReturnType<typeof useChatPendingRemotePresentation>,
      { id: typeof sessionId | undefined }
    >(({ id }) => useChatPendingRemotePresentation({ sessionId: id }), { initialProps: { id: undefined } });

    act(() => {
      result.current.setPendingSnapshot(snapshot());
      result.current.clearIfConverged(snapshot().identity);
    });
    expect(result.current.pendingSnapshot).toBeNull();

    // undefined -> id: a promote, not a switch.
    rerender({ id: sessionId });

    // The late duplicate of the already-converged syncKey must still be rejected: promote did not
    // reset lastConvergedSyncKeyRef the way a switch would have.
    act(() => {
      result.current.setPendingSnapshot(snapshot());
    });
    expect(result.current.pendingSnapshot).toBeNull();
  });

  it("clears the pending snapshot when the session switches to no session (temp mode)", () => {
    const { result, rerender } = renderHook<
      ReturnType<typeof useChatPendingRemotePresentation>,
      { id: typeof sessionId | undefined }
    >(({ id }) => useChatPendingRemotePresentation({ sessionId: id }), { initialProps: { id: sessionId } });

    act(() => {
      result.current.setPendingSnapshot(snapshot());
    });
    expect(result.current.pendingSnapshot).not.toBeNull();

    rerender({ id: undefined });

    expect(result.current.pendingSnapshot).toBeNull();
  });

  it("does not clear the pending snapshot on an unrelated rerender with the same session id", () => {
    const { result, rerender } = renderHook(
      ({ id }: { id: typeof sessionId | undefined }) => useChatPendingRemotePresentation({ sessionId: id }),
      {
        initialProps: { id: sessionId },
      },
    );

    act(() => {
      result.current.setPendingSnapshot(snapshot());
    });

    rerender({ id: sessionId });

    expect(result.current.pendingSnapshot).not.toBeNull();
  });

  it("keeps the presentation state object stable on an unrelated rerender", () => {
    const { result, rerender } = renderHook(
      ({ id }: { id: typeof sessionId | undefined }) => useChatPendingRemotePresentation({ sessionId: id }),
      {
        initialProps: { id: sessionId },
      },
    );
    const initialState = result.current;

    rerender({ id: sessionId });

    expect(result.current).toBe(initialState);
  });

  it("clears the pending snapshot on convergence (self or remote) to the same identity", () => {
    const { result } = renderHook(() => useChatPendingRemotePresentation({ sessionId }));

    act(() => {
      result.current.setPendingSnapshot(
        snapshot({ identity: { ...snapshot().identity, revision: buildSessionRevision(5) } }),
      );
    });
    expect(result.current.pendingSnapshot).not.toBeNull();

    act(() => {
      result.current.clearIfConverged(
        snapshot({ identity: { ...snapshot().identity, revision: buildSessionRevision(5) } }).identity,
      );
    });

    expect(result.current.pendingSnapshot).toBeNull();
  });

  it("does not restore a converged snapshot when its late duplicate arrives", () => {
    const { result } = renderHook(() => useChatPendingRemotePresentation({ sessionId }));
    const convergedSnapshot = snapshot({
      identity: {
        ...snapshot().identity,
        revision: buildSessionRevision(5),
        settlementGeneration: buildSettlementGeneration(5),
      },
    });

    act(() => {
      result.current.setPendingSnapshot(convergedSnapshot);
    });
    expect(result.current.pendingSnapshot).toEqual(convergedSnapshot);

    act(() => {
      result.current.clearIfConverged(convergedSnapshot.identity);
    });
    expect(result.current.pendingSnapshot).toBeNull();

    act(() => {
      result.current.setPendingSnapshot(convergedSnapshot);
    });

    expect(result.current.pendingSnapshot).toBeNull();
  });

  it("does not clear the pending snapshot when a different identity converges", () => {
    const { result } = renderHook(() => useChatPendingRemotePresentation({ sessionId }));

    act(() => {
      result.current.setPendingSnapshot(
        snapshot({ identity: { ...snapshot().identity, revision: buildSessionRevision(5) } }),
      );
    });

    act(() => {
      result.current.clearIfConverged(
        snapshot({ identity: { ...snapshot().identity, revision: buildSessionRevision(6) } }).identity,
      );
    });

    expect(result.current.pendingSnapshot).not.toBeNull();
  });

  it("replaces the pending snapshot when a newer settled snapshot arrives while pending", () => {
    const { result } = renderHook(() => useChatPendingRemotePresentation({ sessionId }));

    act(() => {
      result.current.setPendingSnapshot(
        snapshot({
          identity: {
            ...snapshot().identity,
            revision: buildSessionRevision(5),
            settlementGeneration: buildSettlementGeneration(5),
          },
        }),
      );
    });

    act(() => {
      result.current.setPendingSnapshot(
        snapshot({
          identity: {
            ...snapshot().identity,
            revision: buildSessionRevision(6),
            settlementGeneration: buildSettlementGeneration(6),
          },
        }),
      );
    });

    expect(result.current.pendingSnapshot?.identity.revision).toBe(buildSessionRevision(6));

    act(() => {
      result.current.clearIfConverged(
        snapshot({
          identity: {
            ...snapshot().identity,
            revision: buildSessionRevision(6),
            settlementGeneration: buildSettlementGeneration(6),
          },
        }).identity,
      );
    });

    expect(result.current.pendingSnapshot).toBeNull();
  });

  it("replaces the pending snapshot when only the revision is newer at the same settlement generation", () => {
    const { result } = renderHook(() => useChatPendingRemotePresentation({ sessionId }));

    act(() => {
      result.current.setPendingSnapshot(
        snapshot({
          identity: {
            ...snapshot().identity,
            revision: buildSessionRevision(5),
            settlementGeneration: buildSettlementGeneration(6),
          },
        }),
      );
    });

    act(() => {
      result.current.setPendingSnapshot(
        snapshot({
          identity: {
            ...snapshot().identity,
            revision: buildSessionRevision(6),
            settlementGeneration: buildSettlementGeneration(6),
          },
        }),
      );
    });

    expect(result.current.pendingSnapshot?.identity.revision).toBe(buildSessionRevision(6));
  });

  it("does not replace the pending snapshot when the revision is older at the same settlement generation", () => {
    const { result } = renderHook(() => useChatPendingRemotePresentation({ sessionId }));

    act(() => {
      result.current.setPendingSnapshot(
        snapshot({
          identity: {
            ...snapshot().identity,
            revision: buildSessionRevision(6),
            settlementGeneration: buildSettlementGeneration(6),
          },
        }),
      );
    });

    act(() => {
      result.current.setPendingSnapshot(
        snapshot({
          identity: {
            ...snapshot().identity,
            revision: buildSessionRevision(5),
            settlementGeneration: buildSettlementGeneration(6),
          },
        }),
      );
    });

    expect(result.current.pendingSnapshot?.identity.revision).toBe(buildSessionRevision(6));
  });

  it("does not let a stale (older or equal settlement generation) response overwrite a newer pending snapshot", () => {
    const { result } = renderHook(() => useChatPendingRemotePresentation({ sessionId }));

    act(() => {
      result.current.setPendingSnapshot(
        snapshot({
          identity: {
            ...snapshot().identity,
            revision: buildSessionRevision(6),
            settlementGeneration: buildSettlementGeneration(6),
          },
        }),
      );
    });

    act(() => {
      result.current.setPendingSnapshot(
        snapshot({
          identity: {
            ...snapshot().identity,
            revision: buildSessionRevision(5),
            settlementGeneration: buildSettlementGeneration(5),
          },
        }),
      );
    });

    // The stale response (generation 5) must not overwrite the already-pending newer one
    // (generation 6): neither the pending snapshot nor, by extension, the indicator it drives
    // regress to older content.
    expect(result.current.pendingSnapshot?.identity.revision).toBe(buildSessionRevision(6));
  });

  it("does not let a higher-revision response with an older generation overwrite a newer runtime snapshot", () => {
    const { result } = renderHook(() => useChatPendingRemotePresentation({ sessionId }));

    act(() => {
      result.current.setPendingSnapshot(
        snapshot({
          identity: {
            ...snapshot().identity,
            revision: buildSessionRevision(6),
            settlementGeneration: buildSettlementGeneration(6),
          },
        }),
      );
    });

    act(() => {
      result.current.setPendingSnapshot(
        snapshot({
          identity: {
            ...snapshot().identity,
            revision: buildSessionRevision(7),
            settlementGeneration: buildSettlementGeneration(5),
          },
        }),
      );
    });

    expect(result.current.pendingSnapshot?.identity.revision).toBe(buildSessionRevision(6));
  });

  it("clears the pending snapshot when the session switch render is discarded and retried", async () => {
    const hook = renderDiscardableHook(
      (id: typeof sessionId) => useChatPendingRemotePresentation({ sessionId: id }),
      sessionId,
    );
    act(() => hook.result.current.setPendingSnapshot(snapshot()));

    await hook.startSuspendedTransition(otherSessionId);
    await hook.finishTransition();

    expect(hook.result.current.pendingSnapshot).toBeNull();
  });

  it("keeps the current session's pending snapshot while a session switch is not committed", async () => {
    const hook = renderDiscardableHook(
      (id: typeof sessionId) => useChatPendingRemotePresentation({ sessionId: id }),
      sessionId,
    );
    act(() => hook.result.current.setPendingSnapshot(snapshot()));

    await hook.startSuspendedTransition(otherSessionId);
    await hook.interruptWithUrgentUpdate();

    expect(hook.result.current.pendingSnapshot).toEqual(snapshot());
  });

  it("does not rerender when an already recorded identity converges again", () => {
    let renders = 0;
    const { result } = renderHook(() => {
      renders += 1;
      return useChatPendingRemotePresentation({ sessionId });
    });
    const converge = () => act(() => result.current.clearIfConverged({ ...snapshot().identity }));
    converge();
    converge();
    const settledRenders = renders;

    converge();

    expect(renders).toBe(settledRenders);
  });
});
