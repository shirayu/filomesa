import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { QueryClient } from "@tanstack/react-query";
import { describe, expect, it, vi } from "vitest";
import { z } from "zod";
import { CACHE_KEYS } from "@/constants/cache";
import { ROUTES } from "@/constants/routes.gen";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import { getExpectedSessionRevision, seedSessionRevisionForTest } from "./chatSaveCoordinator";
import {
  getSessionMutationRecoverySnapshot,
  startSessionMutationRecoveryProjection,
} from "./runtimeReconciliationFacade";
import { createSessionDepartureCommand } from "./sessionDeparture";

const ownershipManifest = z
  .object({
    stop_owner_files: z.array(z.object({ path: z.string(), required_symbols: z.array(z.string()) })),
    non_stop_caller_files: z.array(z.string()),
    forbidden_symbols: z.array(z.string()),
  })
  .parse(
    JSON.parse(readFileSync(resolve(process.cwd(), "config/lint/chat-session-departure-ownership.json"), "utf-8")),
  );

const readProductionSource = (path: string): string => readFileSync(path, "utf-8");

describe("createSessionDepartureCommand", () => {
  it("keeps the departure helper caller inventory scoped to the stop owner", () => {
    for (const owner of ownershipManifest.stop_owner_files) {
      const source = readProductionSource(owner.path);
      for (const symbol of owner.required_symbols) {
        expect(source, `${owner.path} must contain ${symbol}`).toContain(symbol);
      }
    }

    for (const path of ownershipManifest.non_stop_caller_files) {
      const source = readProductionSource(path);
      for (const symbol of ownershipManifest.forbidden_symbols) {
        expect(source, `${path} must not call ${symbol}`).not.toContain(symbol);
      }
    }
  });

  it("clears deleted session state and leaves the active route", () => {
    const sessionId = buildSessionId("session-1");
    const clearChat = vi.fn();
    const setCurrentSessionId = vi.fn();
    const navigate = vi.fn();
    const queryClient = new QueryClient();
    vi.spyOn(queryClient, "removeQueries");
    seedSessionRevisionForTest(sessionId, 3);

    const depart = createSessionDepartureCommand({
      queryClient,
      getActiveSessionId: () => sessionId,
      clearChat,
      setCurrentSessionId,
      navigate,
    });

    depart(sessionId, "session-gone");

    expect(queryClient.removeQueries).toHaveBeenNthCalledWith(1, {
      queryKey: CACHE_KEYS.CHAT_HISTORY(sessionId),
    });
    expect(queryClient.removeQueries).toHaveBeenNthCalledWith(2, {
      queryKey: CACHE_KEYS.WORKFLOW_EXECUTION_HISTORY_BASE(sessionId),
    });
    expect(queryClient.removeQueries).toHaveBeenNthCalledWith(3, {
      queryKey: CACHE_KEYS.CHAT_SESSION_META(sessionId),
    });
    expect(clearChat).toHaveBeenCalledTimes(1);
    expect(setCurrentSessionId).toHaveBeenCalledWith(undefined);
    expect(navigate).toHaveBeenCalledWith(ROUTES.CHAT);
    expect(() => getExpectedSessionRevision(sessionId)).toThrow();
  });

  it("removes the recovery projection of a departed session", () => {
    const sessionId = buildSessionId("session-recovery-projection");
    startSessionMutationRecoveryProjection(sessionId, "event");
    expect(getSessionMutationRecoverySnapshot(sessionId)).not.toBeNull();

    createSessionDepartureCommand({
      queryClient: new QueryClient(),
      getActiveSessionId: () => undefined,
      clearChat: vi.fn(),
      setCurrentSessionId: vi.fn(),
      navigate: vi.fn(),
    })(sessionId, "session-gone");

    expect(getSessionMutationRecoverySnapshot(sessionId)).toBeNull();
  });

  it("does not repeat effects for the same session and closed reason", () => {
    const sessionId = buildSessionId("session-1");
    const queryClient = new QueryClient();
    vi.spyOn(queryClient, "removeQueries");
    const clearChat = vi.fn();
    const setCurrentSessionId = vi.fn();
    const navigate = vi.fn();
    const depart = createSessionDepartureCommand({
      queryClient,
      getActiveSessionId: () => sessionId,
      clearChat,
      setCurrentSessionId,
      navigate,
    });

    depart(sessionId, "session-gone");
    depart(sessionId, "session-gone");

    expect(queryClient.removeQueries).toHaveBeenCalledTimes(3);
    expect(clearChat).toHaveBeenCalledTimes(1);
    expect(setCurrentSessionId).toHaveBeenCalledTimes(1);
    expect(navigate).toHaveBeenCalledTimes(1);
  });

  it("clears an inactive session without changing the active route", () => {
    const sessionId = buildSessionId("session-1");
    const activeSessionId = buildSessionId("session-2");
    const queryClient = new QueryClient();
    vi.spyOn(queryClient, "removeQueries");
    const clearChat = vi.fn();
    const setCurrentSessionId = vi.fn();
    const navigate = vi.fn();
    const depart = createSessionDepartureCommand({
      queryClient,
      getActiveSessionId: () => activeSessionId,
      clearChat,
      setCurrentSessionId,
      navigate,
    });

    depart(sessionId, "session-gone");

    expect(queryClient.removeQueries).toHaveBeenCalledTimes(3);
    expect(clearChat).not.toHaveBeenCalled();
    expect(setCurrentSessionId).not.toHaveBeenCalled();
    expect(navigate).not.toHaveBeenCalled();
  });
});
