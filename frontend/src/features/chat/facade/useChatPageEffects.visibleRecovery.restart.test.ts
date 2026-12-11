import type { QueryClient } from "@tanstack/react-query";
import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { authRecoveryService } from "@/hooks/auth/authRecoveryService";
import { buildSessionId, buildSessionRevision, buildSettlementGeneration } from "@/test/utils/semantic-type-builders";
import {
  closeSessionMutationGate,
  registerSessionMutationGateClosedListener,
  resetChatSaveCoordinatorForTest,
} from "../sessions/chatSaveCoordinator";
import { chatSessionService } from "../sessions/chatSessionService";
import { createLocalStreamLifecycle } from "../sessions/localStreamLifecycle";
import { resetRuntimeUpgradeOwnerForTests } from "../sessions/runtimeReconciliationUpgradeOwner";
import { createTestQueryClient } from "./useChatPageEffects.testUtils";
import { useVisibleHistoryRecoveryEffect } from "./useChatPageEffects.visibleRecovery";

vi.mock("@/features/chat/sessions/sessionDepartureManager", () => ({
  useOptionalSessionDepartureManager: () => ({ command: vi.fn() }),
}));

const sessionA = buildSessionId("session-a");
const sessionB = buildSessionId("session-b");

describe("visible history recovery restart of a closed gate", () => {
  let queryClient: QueryClient;
  let probe: ReturnType<typeof vi.spyOn>;
  const gateClosed = vi.fn();
  let unregister: () => void;

  beforeEach(() => {
    vi.useFakeTimers();
    vi.spyOn(Math, "random").mockReturnValue(0);
    vi.spyOn(document, "visibilityState", "get").mockReturnValue("visible");
    authRecoveryService.resetForTesting();
    resetChatSaveCoordinatorForTest();
    resetRuntimeUpgradeOwnerForTests();
    gateClosed.mockReset();
    unregister = registerSessionMutationGateClosedListener(gateClosed);
    queryClient = createTestQueryClient();
    probe = vi.spyOn(chatSessionService, "probeRuntimeHistory").mockResolvedValue({
      status: "settled" as const,
      revision: buildSessionRevision(5),
      settlement_generation: buildSettlementGeneration(3),
    });
  });

  afterEach(() => {
    unregister();
    cleanup();
    vi.clearAllTimers();
    vi.useRealTimers();
    vi.restoreAllMocks();
    authRecoveryService.resetForTesting();
    resetChatSaveCoordinatorForTest();
    resetRuntimeUpgradeOwnerForTests();
  });

  const advance = async (milliseconds: number) => {
    await act(async () => {
      vi.advanceTimersByTime(milliseconds);
      await Promise.resolve();
      await Promise.resolve();
      await Promise.resolve();
    });
  };

  it("starts recovery for a reselected session whose gate closed while it was not current, by the first probe", async () => {
    closeSessionMutationGate(sessionB);
    gateClosed.mockClear();
    const { rerender } = renderHook(
      ({ current }: { current: typeof sessionA | typeof sessionB }) =>
        useVisibleHistoryRecoveryEffect({
          sessionId: current,
          currentSessionId: current,
          isTempMode: false,
          isStreaming: false,
          queryClient,
          localStreamLifecycle: createLocalStreamLifecycle(),
          lastAppliedSettlementGenerationRef: { current: null },
        }),
      { initialProps: { current: sessionA } },
    );

    rerender({ current: sessionB });
    await advance(10_000);

    expect(probe).toHaveBeenCalledWith(sessionB, expect.anything());
    expect(gateClosed).toHaveBeenCalledWith(sessionB, undefined);
  });

  it("re-notifies the closed gate on every probe interval, which is the restart path for a stalled recovery", async () => {
    closeSessionMutationGate(sessionA);
    gateClosed.mockClear();
    renderHook(() =>
      useVisibleHistoryRecoveryEffect({
        sessionId: sessionA,
        currentSessionId: sessionA,
        isTempMode: false,
        isStreaming: false,
        queryClient,
        localStreamLifecycle: createLocalStreamLifecycle(),
        lastAppliedSettlementGenerationRef: { current: null },
      }),
    );

    await advance(10_000);
    expect(gateClosed).toHaveBeenCalledTimes(1);
    await advance(10_000);
    expect(gateClosed).toHaveBeenCalledTimes(2);
  });
});
