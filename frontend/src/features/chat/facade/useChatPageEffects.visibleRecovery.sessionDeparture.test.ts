import type { QueryClient } from "@tanstack/react-query";
import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { authRecoveryService } from "@/hooks/auth/authRecoveryService";
import { buildSessionId, buildSessionRevision, buildSettlementGeneration } from "@/test/utils/semantic-type-builders";
import type { SettlementGeneration } from "@/types/semantic-types.gen";
import {
  getExpectedSessionRevision,
  isSessionMutationGateClosed,
  resetChatSaveCoordinatorForTest,
  seedSessionRevisionForTest,
} from "../sessions/chatSaveCoordinator";
import { chatSessionService } from "../sessions/chatSessionService";
import { createLocalStreamLifecycle } from "../sessions/localStreamLifecycle";
import { resetRuntimeUpgradeOwnerForTests } from "../sessions/runtimeReconciliationUpgradeOwner";
import { createTestQueryClient } from "./useChatPageEffects.testUtils";
import { useVisibleHistoryRecoveryEffect } from "./useChatPageEffects.visibleRecovery";

const mockDepartureCommand = vi.hoisted(() => vi.fn());

vi.mock("@/features/chat/sessions/sessionDepartureManager", () => ({
  useOptionalSessionDepartureManager: () => ({ command: mockDepartureCommand }),
}));

const sessionId = buildSessionId("session-1");

describe("visible history recovery session departure", () => {
  let queryClient: QueryClient;
  let settlementGenerationRef: { current: SettlementGeneration | null };
  let probe: ReturnType<typeof vi.spyOn>;
  let localStreamLifecycle: ReturnType<typeof createLocalStreamLifecycle>;

  beforeEach(() => {
    vi.useFakeTimers();
    vi.spyOn(Math, "random").mockReturnValue(0);
    vi.spyOn(document, "visibilityState", "get").mockReturnValue("visible");
    vi.stubGlobal("requestAnimationFrame", (callback: FrameRequestCallback) =>
      window.setTimeout(() => callback(performance.now()), 16),
    );
    vi.stubGlobal("cancelAnimationFrame", (handle: number) => window.clearTimeout(handle));
    authRecoveryService.resetForTesting();
    mockDepartureCommand.mockReset();
    resetChatSaveCoordinatorForTest();
    resetRuntimeUpgradeOwnerForTests();
    seedSessionRevisionForTest(sessionId, 7);
    queryClient = createTestQueryClient();
    localStreamLifecycle = createLocalStreamLifecycle();
    settlementGenerationRef = { current: buildSettlementGeneration(11) };
    probe = vi.spyOn(chatSessionService, "probeRuntimeHistory").mockRejectedValue({
      status: 404,
      error_id: "11111111-1111-4111-8111-111111111111",
      error_code: "error.chat.sessionNotFound",
      category: "chat",
      detail: "Chat session not found",
      workflow_error_policy: null,
    });
  });

  afterEach(() => {
    cleanup();
    vi.clearAllTimers();
    vi.useRealTimers();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    authRecoveryService.resetForTesting();
    resetChatSaveCoordinatorForTest();
    resetRuntimeUpgradeOwnerForTests();
  });

  it("hands SESSION_NOT_FOUND to departure without entering auth recovery", async () => {
    const recover = vi.spyOn(authRecoveryService, "recover").mockResolvedValue({
      status: "transient-failed",
      error: new Error("Refresh unavailable"),
    });

    renderHook(() =>
      useVisibleHistoryRecoveryEffect({
        sessionId,
        currentSessionId: sessionId,
        isTempMode: false,
        isStreaming: false,
        queryClient,
        localStreamLifecycle,
        lastAppliedSettlementGenerationRef: settlementGenerationRef,
      }),
    );

    await act(async () => {
      vi.advanceTimersByTime(10_000);
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(probe).toHaveBeenCalledOnce();
    expect(recover).not.toHaveBeenCalled();
    expect(mockDepartureCommand).toHaveBeenCalledOnce();
    expect(mockDepartureCommand).toHaveBeenCalledWith(sessionId, "session-gone");
    expect(authRecoveryService.getAuthRequiredSnapshot()).toBeNull();
    expect(isSessionMutationGateClosed(sessionId)).toBe(false);
    expect(getExpectedSessionRevision(sessionId)).toBe(buildSessionRevision(7));
    expect(queryClient.invalidateQueries).not.toHaveBeenCalled();
    expect(queryClient.refetchQueries).not.toHaveBeenCalled();
    expect(queryClient.setQueryData).not.toHaveBeenCalled();
  });
});
