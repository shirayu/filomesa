import type { QueryClient } from "@tanstack/react-query";
import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { authRecoveryService } from "@/hooks/auth/authRecoveryService";
import { buildSessionId, buildSessionRevision, buildSettlementGeneration } from "@/test/utils/semantic-type-builders";
import { resetChatSaveCoordinatorForTest, seedSessionRevisionForTest } from "../sessions/chatSaveCoordinator";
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

describe("visible history recovery contract failures", () => {
  let queryClient: QueryClient;
  let probe: ReturnType<typeof vi.spyOn>;

  beforeEach(() => {
    vi.useFakeTimers();
    vi.spyOn(Math, "random").mockReturnValue(0);
    vi.spyOn(document, "visibilityState", "get").mockReturnValue("visible");
    authRecoveryService.resetForTesting();
    mockDepartureCommand.mockReset();
    resetChatSaveCoordinatorForTest();
    resetRuntimeUpgradeOwnerForTests();
    seedSessionRevisionForTest(sessionId, 7);
    queryClient = createTestQueryClient();
    probe = vi.spyOn(chatSessionService, "probeRuntimeHistory").mockResolvedValue({
      status: "settled",
      revision: buildSessionRevision(7),
      settlement_generation: buildSettlementGeneration(11),
    });
  });

  afterEach(() => {
    cleanup();
    vi.clearAllTimers();
    vi.useRealTimers();
    vi.restoreAllMocks();
    authRecoveryService.resetForTesting();
    resetChatSaveCoordinatorForTest();
    resetRuntimeUpgradeOwnerForTests();
  });

  it("logs probe validation details without starting reconciliation", async () => {
    const consoleError = vi.spyOn(console, "error").mockImplementation(() => undefined);
    probe.mockResolvedValueOnce({ status: "settled", revision: "invalid" });
    renderHook(() =>
      useVisibleHistoryRecoveryEffect({
        sessionId,
        currentSessionId: sessionId,
        isTempMode: false,
        queryClient,
        localStreamLifecycle: createLocalStreamLifecycle(),
        isStreaming: false,
        lastAppliedSettlementGenerationRef: { current: buildSettlementGeneration(11) },
      }),
    );

    await act(async () => {
      vi.advanceTimersByTime(10_000);
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(consoleError).toHaveBeenCalledWith(
      "Runtime history probe contract failure:",
      expect.stringContaining("'revision':"),
    );
    expect(queryClient.refetchQueries).not.toHaveBeenCalled();
  });
});
