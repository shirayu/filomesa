import { readdirSync, readFileSync } from "node:fs";
import { join, relative } from "node:path";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import type { ChatSessionResponse } from "@/types/api/types.gen";
import { parseSessionRevision, type SessionId } from "@/types/semantic-types.gen";
import {
  ChatSessionRevisionUnknownError,
  commitAcceptedApplyRevision,
  commitRevisionFromCreateResponse,
  commitRevisionFromMutationResponse,
  getExpectedSessionRevision,
  isPersistedMutationInFlight,
  isSessionMutationGateClosed,
  registerSessionRevisionRecovery,
  resetChatSaveCoordinatorForTest,
  runPersistedSessionMutation,
  runPersistedSessionStreamStart,
  SessionMutationGateClosedError,
  seedSessionRevisionForTest,
} from "./chatSaveCoordinator";

const sessionId = (value: string) => buildSessionId(value);
const sessionResponse = (id: SessionId, revision: number): ChatSessionResponse => ({
  id,
  user_id: buildUserId("user-1"),
  title: "Session",
  created_at: "2026-07-14T00:00:00Z",
  last_activity: "2026-07-14T00:00:00Z",
  revision: parseSessionRevision(revision),
});
const createDeferred = () => {
  let resolve!: () => void;
  const promise = new Promise<void>((innerResolve) => {
    resolve = innerResolve;
  });
  return { promise, resolve };
};
const collectSourceFiles = (directory: string): string[] => {
  const entries = readdirSync(directory, { withFileTypes: true });
  return entries.flatMap((entry) => {
    const path = join(directory, entry.name);
    if (entry.isDirectory()) {
      return collectSourceFiles(path);
    }
    if (!/\.(ts|tsx)$/.test(entry.name) || /\.test\.(ts|tsx)$/.test(entry.name)) {
      return [];
    }
    return [path];
  });
};
describe("chatSaveCoordinator", () => {
  beforeEach(() => {
    resetChatSaveCoordinatorForTest();
  });
  it("throws a typed error when revision is unknown", () => {
    expect(() => getExpectedSessionRevision(sessionId("missing"))).toThrow(ChatSessionRevisionUnknownError);
  });
  it("commits revisions from API response commit sources", () => {
    const id = sessionId("session-1");
    commitRevisionFromMutationResponse(sessionResponse(id, 3));
    expect(getExpectedSessionRevision(id)).toBe(3);
    commitRevisionFromCreateResponse(sessionResponse(id, 4));
    expect(getExpectedSessionRevision(id)).toBe(4);
    seedSessionRevisionForTest(id, undefined);
    expect(getExpectedSessionRevision(id)).toBe(4);
  });
  it("does not let stale response revisions move a session backward", () => {
    const id = sessionId("session-1");
    seedSessionRevisionForTest(id, 5);
    commitRevisionFromCreateResponse(sessionResponse(id, 4));
    expect(getExpectedSessionRevision(id)).toBe(5);
    commitRevisionFromMutationResponse(sessionResponse(id, 3));
    expect(getExpectedSessionRevision(id)).toBe(5);
    seedSessionRevisionForTest(id, 6);
    expect(getExpectedSessionRevision(id)).toBe(6);
  });
  it("keeps a recovered high revision when a pending mutation commits a lower stale response", async () => {
    const id = sessionId("session-1");
    seedSessionRevisionForTest(id, 2);
    await registerSessionRevisionRecovery(id, async () => parseSessionRevision(5));
    await runPersistedSessionMutation(
      id,
      async (expectedRevision) => {
        expect(expectedRevision).toBe(5);
        return { revision: parseSessionRevision(4) };
      },
      (result) => seedSessionRevisionForTest(id, result.revision),
    );
    expect(getExpectedSessionRevision(id)).toBe(5);
  });
  it("serializes persisted mutations for the same session and reads revision immediately before each run", async () => {
    const id = sessionId("session-1");
    const executionOrder: string[] = [];
    const releaseFirst = createDeferred();
    seedSessionRevisionForTest(id, 1);
    const first = runPersistedSessionMutation(
      id,
      async (expectedRevision) => {
        executionOrder.push(`first:${expectedRevision}`);
        await releaseFirst.promise;
        return { revision: parseSessionRevision(2) };
      },
      (result) => seedSessionRevisionForTest(id, result.revision),
    );
    const second = runPersistedSessionMutation(id, async (expectedRevision) => {
      executionOrder.push(`second:${expectedRevision}`);
      return { revision: parseSessionRevision(3) };
    });
    await Promise.resolve();
    expect(executionOrder).toEqual(["first:1"]);
    releaseFirst.resolve();
    await Promise.all([first, second]);
    expect(executionOrder).toEqual(["first:1", "second:2"]);
  });
  it("reports in-flight persisted mutation state while a queued task is running and clears after it settles", async () => {
    const id = sessionId("session-1");
    const release = createDeferred();
    seedSessionRevisionForTest(id, 1);
    expect(isPersistedMutationInFlight(id)).toBe(false);
    const mutation = runPersistedSessionMutation(id, async () => {
      await release.promise;
      return { revision: parseSessionRevision(2) };
    });
    await Promise.resolve();
    expect(isPersistedMutationInFlight(id)).toBe(true);
    release.resolve();
    await mutation;
    // persistedMutationQueues clears via a microtask chained onto the settled task promise
    // (`void tail.then(...)` in enqueuePersistedSessionTask), one tick after the awaited mutation
    // itself resolves.
    await Promise.resolve();
    expect(isPersistedMutationInFlight(id)).toBe(false);
  });
  it("does not block unrelated sessions", async () => {
    const firstId = sessionId("session-1");
    const secondId = sessionId("session-2");
    const releaseFirst = createDeferred();
    const operation = vi.fn();
    seedSessionRevisionForTest(firstId, 1);
    seedSessionRevisionForTest(secondId, 5);
    const first = runPersistedSessionMutation(firstId, async () => {
      await releaseFirst.promise;
    });
    const second = runPersistedSessionMutation(secondId, async (expectedRevision) => {
      operation(expectedRevision);
    });
    await second;
    expect(operation).toHaveBeenCalledWith(5);
    releaseFirst.resolve();
    await first;
  });
  it("does not wedge the queue after a rejected mutation", async () => {
    const id = sessionId("session-1");
    seedSessionRevisionForTest(id, 1);
    await expect(
      runPersistedSessionMutation(id, async () => {
        throw new Error("conflict");
      }),
    ).rejects.toThrow("conflict");
    await expect(runPersistedSessionMutation(id, async (expectedRevision) => expectedRevision)).resolves.toBe(1);
  });
  it("gates persisted stream start behind pending mutations", async () => {
    const id = sessionId("session-1");
    const releaseSave = createDeferred();
    const executionOrder: string[] = [];
    seedSessionRevisionForTest(id, 1);
    const save = runPersistedSessionMutation(
      id,
      async (expectedRevision) => {
        executionOrder.push(`save:${expectedRevision}`);
        await releaseSave.promise;
        return { revision: parseSessionRevision(2) };
      },
      (result) => seedSessionRevisionForTest(id, result.revision),
    );
    const streamStart = runPersistedSessionStreamStart(id, async (expectedRevision) => {
      executionOrder.push(`stream:${expectedRevision}`);
      return "stream";
    });
    await Promise.resolve();
    expect(executionOrder).toEqual(["save:1"]);
    releaseSave.resolve();
    await expect(streamStart).resolves.toBe("stream");
    await save;
    expect(executionOrder).toEqual(["save:1", "stream:2"]);
  });
  it("refreshes revision before starting a persisted stream", async () => {
    const id = sessionId("session-1");
    const executionOrder: string[] = [];
    seedSessionRevisionForTest(id, 1);
    await expect(
      runPersistedSessionStreamStart(
        id,
        async (expectedRevision) => {
          executionOrder.push(`stream:${expectedRevision}`);
          return "stream";
        },
        async () => {
          executionOrder.push("recover");
          return parseSessionRevision(2);
        },
      ),
    ).resolves.toBe("stream");
    expect(executionOrder).toEqual(["recover", "stream:2"]);
  });
  it("recovers an unknown revision before starting a persisted stream", async () => {
    const id = sessionId("session-1");
    const executionOrder: string[] = [];
    await expect(
      runPersistedSessionStreamStart(
        id,
        async (expectedRevision) => {
          executionOrder.push(`stream:${expectedRevision}`);
          return "stream";
        },
        async () => {
          executionOrder.push("recover");
          return parseSessionRevision(9);
        },
      ),
    ).resolves.toBe("stream");
    expect(executionOrder).toEqual(["recover", "stream:9"]);
    expect(getExpectedSessionRevision(id)).toBe(9);
  });
  it("does not start a persisted stream when unknown revision recovery returns no revision", async () => {
    const id = sessionId("session-1");
    const operation = vi.fn();
    await expect(runPersistedSessionStreamStart(id, operation, async () => undefined)).rejects.toThrow(
      ChatSessionRevisionUnknownError,
    );
    expect(operation).not.toHaveBeenCalled();
  });
  it("propagates persisted stream recovery errors without rewriting them as unknown revision", async () => {
    const id = sessionId("session-1");
    const recoveryError = new Error("network failed");
    const operation = vi.fn();
    await expect(
      runPersistedSessionStreamStart(id, operation, async () => {
        throw recoveryError;
      }),
    ).rejects.toBe(recoveryError);
    expect(operation).not.toHaveBeenCalled();
  });
  it("unknowns the revision and closes the gate on a 409 during a persisted stream, without running the metadata-sourced error recovery", async () => {
    const id = sessionId("session-1");
    const recoverAfterError = vi.fn().mockResolvedValue(parseSessionRevision(99));
    seedSessionRevisionForTest(id, 3);
    const stream = runPersistedSessionStreamStart(
      id,
      async () => {
        throw Object.assign(new Error("session revision conflict"), {
          error_code: "error.chat.sessionRevisionConflict",
        });
      },
      undefined,
      recoverAfterError,
    );
    await expect(stream).rejects.toThrow("session revision conflict");
    expect(recoverAfterError).not.toHaveBeenCalled();
    expect(() => getExpectedSessionRevision(id)).toThrow(ChatSessionRevisionUnknownError);
    expect(isSessionMutationGateClosed(id)).toBe(true);
    await expect(runPersistedSessionMutation(id, vi.fn())).rejects.toThrow(SessionMutationGateClosedError);
    commitAcceptedApplyRevision(id, parseSessionRevision(4));
    expect(isSessionMutationGateClosed(id)).toBe(false);
    expect(getExpectedSessionRevision(id)).toBe(4);
  });
  it("gates later mutations behind stream error recovery before releasing the queue", async () => {
    const id = sessionId("session-1");
    const releaseRecovery = createDeferred();
    const executionOrder: string[] = [];
    seedSessionRevisionForTest(id, 3);
    const stream = runPersistedSessionStreamStart(
      id,
      async (expectedRevision) => {
        executionOrder.push(`stream:${expectedRevision}`);
        throw new Error("aborted stream");
      },
      undefined,
      async () => {
        executionOrder.push("recover:start");
        await releaseRecovery.promise;
        executionOrder.push("recover:done");
        return parseSessionRevision(5);
      },
    );
    const nextMutation = runPersistedSessionMutation(id, async (expectedRevision) => {
      executionOrder.push(`next:${expectedRevision}`);
      return expectedRevision;
    });
    await Promise.resolve();
    await Promise.resolve();
    expect(executionOrder).toEqual(["stream:3", "recover:start"]);
    releaseRecovery.resolve();
    await expect(stream).rejects.toThrow("aborted stream");
    await expect(nextMutation).resolves.toBe(5);
    expect(executionOrder).toEqual(["stream:3", "recover:start", "recover:done", "next:5"]);
  });
  it("gates later mutations behind revision recovery", async () => {
    const id = sessionId("session-1");
    const releaseRecovery = createDeferred();
    const executionOrder: string[] = [];
    seedSessionRevisionForTest(id, 2);
    const recovery = registerSessionRevisionRecovery(id, async () => {
      executionOrder.push("recover:start");
      await releaseRecovery.promise;
      executionOrder.push("recover:done");
      return parseSessionRevision(4);
    });
    const nextMutation = runPersistedSessionMutation(id, async (expectedRevision) => {
      executionOrder.push(`next:${expectedRevision}`);
      return expectedRevision;
    });
    await Promise.resolve();
    expect(executionOrder).toEqual(["recover:start"]);
    releaseRecovery.resolve();
    await recovery;
    await expect(nextMutation).resolves.toBe(4);
    expect(executionOrder).toEqual(["recover:start", "recover:done", "next:4"]);
  });
  it("runs revision recovery even when the revision is unknown", async () => {
    const id = sessionId("session-1");
    const executionOrder: string[] = [];
    await registerSessionRevisionRecovery(id, async () => {
      executionOrder.push("recover");
      return parseSessionRevision(6);
    });
    await expect(runPersistedSessionMutation(id, async (expectedRevision) => expectedRevision)).resolves.toBe(6);
    expect(executionOrder).toEqual(["recover"]);
  });
  it("does not run later mutations when unknown revision recovery returns no revision", async () => {
    const id = sessionId("session-1");
    await expect(registerSessionRevisionRecovery(id, async () => undefined)).rejects.toThrow(
      ChatSessionRevisionUnknownError,
    );
    await expect(runPersistedSessionMutation(id, async (expectedRevision) => expectedRevision)).rejects.toThrow(
      ChatSessionRevisionUnknownError,
    );
  });
  it.each([
    ["auth-required", { error_code: "error.auth.required", status: 401 }],
    ["deleted", { error_code: "error.chat.sessionNotFound", status: 404 }],
    ["malformed", new SyntaxError("Unexpected token in JSON")],
  ])(
    "blocks later persisted mutations when history-revision recovery fails as %s instead of guessing a revision",
    async (_label, recoveryError) => {
      const id = sessionId("session-1");
      await expect(
        registerSessionRevisionRecovery(id, async () => {
          throw recoveryError;
        }),
      ).rejects.toBe(recoveryError);
      await expect(runPersistedSessionMutation(id, async (expectedRevision) => expectedRevision)).rejects.toThrow(
        ChatSessionRevisionUnknownError,
      );
    },
  );
  it("recovers unknown revisions inside the persisted mutation queue", async () => {
    const id = sessionId("session-1");
    const executionOrder: string[] = [];
    await expect(
      runPersistedSessionMutation(
        id,
        async (expectedRevision) => {
          executionOrder.push(`mutation:${expectedRevision}`);
          return { revision: parseSessionRevision(8) };
        },
        (result) => seedSessionRevisionForTest(id, result.revision),
        {
          recoverRevisionOnUnknown: async () => {
            executionOrder.push("recover");
            return parseSessionRevision(7);
          },
        },
      ),
    ).resolves.toEqual({ revision: parseSessionRevision(8) });
    expect(executionOrder).toEqual(["recover", "mutation:7"]);
    expect(getExpectedSessionRevision(id)).toBe(8);
  });
  it("unknowns the revision and closes the gate after a rejected mutation, rejecting further mutations until a settled runtime history accepted apply reopens it", async () => {
    // Simulates tab B resending against a stale revision while tab A's edit-and-submit terminal
    // has already advanced the backend session. The backend rejects with
    // SESSION_REVISION_CONFLICT; per the revision freshness contract this unknowns the revision and closes
    // the persisted mutation gate, so a further mutation attempt is rejected outright (never sent
    // with the same stale revision) and a plain response commit does not reopen the gate. Only a
    // settled runtime history accepted apply (commitAcceptedApplyRevision) may.
    const id = sessionId("session-1");
    seedSessionRevisionForTest(id, 3);
    await expect(
      runPersistedSessionMutation(id, async (expectedRevision) => {
        expect(expectedRevision).toBe(3);
        throw Object.assign(new Error("conflict"), { error_code: "error.chat.sessionRevisionConflict" });
      }),
    ).rejects.toThrow("conflict");
    expect(() => getExpectedSessionRevision(id)).toThrow(ChatSessionRevisionUnknownError);
    expect(isSessionMutationGateClosed(id)).toBe(true);
    await expect(runPersistedSessionMutation(id, vi.fn())).rejects.toThrow(SessionMutationGateClosedError);
    commitRevisionFromMutationResponse(sessionResponse(id, 4));
    expect(isSessionMutationGateClosed(id)).toBe(true);
    expect(() => getExpectedSessionRevision(id)).toThrow(ChatSessionRevisionUnknownError);
    commitAcceptedApplyRevision(id, parseSessionRevision(4));
    expect(isSessionMutationGateClosed(id)).toBe(false);
    expect(getExpectedSessionRevision(id)).toBe(4);
  });
  it("does not run a persisted mutation when unknown revision recovery fails", async () => {
    const id = sessionId("session-1");
    const operation = vi.fn();
    await expect(
      runPersistedSessionMutation(id, operation, undefined, {
        recoverRevisionOnUnknown: async () => undefined,
      }),
    ).rejects.toThrow(ChatSessionRevisionUnknownError);
    expect(operation).not.toHaveBeenCalled();
  });
  it("keeps cross-tab event code out of revision commit sources", () => {
    const checkedFiles = [
      "frontend/src/services/crossTabEvents.ts",
      "frontend/src/services/crossTabEvents.contract.ts",
      "frontend/src/features/chat/sessions/chatSessionEvents.ts",
      "frontend/src/features/chat/sessions/useChatCrossTabSessionSync.ts",
    ];
    for (const path of checkedFiles) {
      const source = readFileSync(path, "utf-8");
      expect(source).not.toContain("commitRevisionFrom");
      expect(source).not.toContain("commitSessionRevision");
      expect(source).not.toContain("commitAcceptedApplyRevision");
    }
  });
  it("keeps production revision commit sources on the coordinator allowlist", () => {
    const allowed = new Set([
      "frontend/src/features/chat/facade/remotePresentationApply.ts",
      "frontend/src/features/chat/facade/useChatPageEffects.sessionHistory.graphLoad.ts",
      "frontend/src/features/chat/facade/useChatPageEffects.sessionHistory.localCanonicalSync.ts",
      "frontend/src/features/chat/facade/useChatPageEffects.sessionHistory.applyOwner.ts",
      "frontend/src/features/chat/facade/useChatPageEffects.sessionHistory.titleOnlyEquivalence.ts",
      "frontend/src/features/chat/hooks/useChatStreaming.streamExecution.ts",
      "frontend/src/features/chat/import-export/useChatImport.ts",
      "frontend/src/features/chat/sessions/chatSaveCoordinator.ts",
      "frontend/src/features/chat/sessions/chatSessionService.ts",
    ]);
    const commitSourceMarkers = ["commitRevisionFrom", "commitAcceptedApplyRevision"];
    const offenders = collectSourceFiles("frontend/src")
      .map((path) => relative(process.cwd(), path))
      .filter((path) => {
        const source = readFileSync(path, "utf-8");
        return commitSourceMarkers.some((marker) => source.includes(marker)) && !allowed.has(path);
      });
    expect(offenders).toEqual([]);
  });
  it("keeps raw save-session API calls out of existing update production paths", () => {
    const allowed = new Set([
      "frontend/src/features/chat/import-export/useChatImport.ts",
      "frontend/src/features/chat/sessions/chatSessionService.ts",
    ]);
    const offenders = collectSourceFiles("frontend/src")
      .map((path) => relative(process.cwd(), path))
      .filter((path) => !path.startsWith("frontend/src/types/api/"))
      .filter((path) => {
        const source = readFileSync(path, "utf-8");
        return source.includes("saveChatSessionApiSessionsPost") && !allowed.has(path);
      });
    expect(offenders).toEqual([]);
  });
});
