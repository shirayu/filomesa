import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import type { ChatSessionResponse } from "@/types/api/types.gen";
import { parseSessionRevision } from "@/types/semantic-types.gen";
import {
  ChatSessionRevisionUnknownError,
  commitAcceptedApplyRevision,
  commitRevisionFromMutationResponse,
  getExpectedSessionRevision,
  isSessionMutationGateClosed,
  resetChatSaveCoordinatorForTest,
  runPersistedSessionMutation,
  SessionMutationGateClosedError,
  seedSessionRevisionForTest,
} from "./chatSaveCoordinator";

const sessionId = buildSessionId("cross-tab-conflict");

const sessionResponse = (revision: number): ChatSessionResponse =>
  ({
    id: sessionId,
    user_id: buildUserId("cross-tab-conflict-user"),
    title: "Session",
    created_at: "2026-07-14T00:00:00Z",
    last_activity: "2026-07-14T00:00:00Z",
    revision: parseSessionRevision(revision),
  }) satisfies ChatSessionResponse;

const createDeferred = () => {
  let resolve!: () => void;
  const promise = new Promise<void>((innerResolve) => {
    resolve = innerResolve;
  });
  return { promise, resolve };
};

describe("cross-tab 409 characterization fixture", () => {
  beforeEach(() => {
    resetChatSaveCoordinatorForTest();
  });

  afterEach(() => {
    resetChatSaveCoordinatorForTest();
  });

  it("unknowns the revision and closes the gate on a 409, and only a settled runtime history accepted apply (not a plain response commit) reopens it", async () => {
    // Fixture identity: plain-response, local-mutation, conflict-409, plain-response-arrival,
    // accepted-apply. Capability: the deferred barriers make this exact cross-tab order
    // reproducible. This is the revision-recovery oracle, not a characterization of the
    // superseded behavior (which staled the revision across the 409).
    seedSessionRevisionForTest(sessionId, 3);
    const releaseMutation = createDeferred();
    const releasePlainResponse = createDeferred();
    const order: string[] = [];

    const plainResponse = (async () => {
      order.push("plain-response-start");
      await releasePlainResponse.promise;
      order.push("plain-response-arrival");
      // A plain response commit is never a revision source while the gate is closed (revision
      // freshness contract); it must not reopen the gate even though it lands after the 409.
      commitRevisionFromMutationResponse(sessionResponse(4));
    })();

    const localMutation = runPersistedSessionMutation(sessionId, async (expectedRevision) => {
      order.push(`local-mutation:${expectedRevision}`);
      await releaseMutation.promise;
      order.push("conflict-409");
      throw Object.assign(new Error("session revision conflict"), {
        error_code: "error.chat.sessionRevisionConflict",
      });
    });

    await Promise.resolve();
    expect(order).toEqual(["plain-response-start", "local-mutation:3"]);

    releaseMutation.resolve();
    await expect(localMutation).rejects.toThrow("session revision conflict");
    expect(order).toEqual(["plain-response-start", "local-mutation:3", "conflict-409"]);
    expect(() => getExpectedSessionRevision(sessionId)).toThrow(ChatSessionRevisionUnknownError);
    expect(isSessionMutationGateClosed(sessionId)).toBe(true);

    releasePlainResponse.resolve();
    await plainResponse;
    expect(order).toEqual(["plain-response-start", "local-mutation:3", "conflict-409", "plain-response-arrival"]);
    // The plain response commit above must not have reopened the gate or committed a revision.
    expect(() => getExpectedSessionRevision(sessionId)).toThrow(ChatSessionRevisionUnknownError);
    expect(isSessionMutationGateClosed(sessionId)).toBe(true);

    const staleMutation = runPersistedSessionMutation(sessionId, async (expectedRevision) => expectedRevision);
    await expect(staleMutation).rejects.toThrow(SessionMutationGateClosedError);

    // Only a settled runtime history accepted apply reopens the gate and commits the revision.
    commitAcceptedApplyRevision(sessionId, parseSessionRevision(4));
    expect(isSessionMutationGateClosed(sessionId)).toBe(false);

    const nextMutationRevisions: number[] = [];
    await runPersistedSessionMutation(sessionId, async (expectedRevision) => {
      nextMutationRevisions.push(expectedRevision);
      return expectedRevision;
    });
    expect(nextMutationRevisions).toEqual([4]);
  });
});
