import { afterEach, describe, expect, it, vi } from "vitest";
import {
  type RuntimeHistoryApplyContext,
  registerRuntimeHistoryApplyOwner,
} from "@/features/chat/sessions/runtimeHistoryApplyOwner";
import { renderDiscardableHook } from "@/test/utils/discarded-render";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import { useChatPageEffects } from "./useChatPageEffects";
import { createParams } from "./useChatPageEffects.session.fixtures";
import { commitSettledHistoryForApplyOwner } from "./useChatPageEffects.sessionHistory.applyOwner";
import { useSessionHistoryApplyOwner } from "./useChatPageEffects.sessionHistory.applyOwnerRegistration";

vi.mock("@/features/chat/sessions/runtimeHistoryApplyOwner", { spy: true });
vi.mock("./useChatPageEffects.sessionHistory.applyOwner", { spy: true });
vi.mock("@/features/chat/sessions/chatSessionService", () => ({
  chatSessionService: { saveSession: vi.fn() },
}));

describe("chat session judgements and discarded renders", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("records a finished completion only once the render that ends loading commits", async () => {
    const justFinishedAwaitingReconciliationRef = { current: false };
    const params = createParams({ isLoading: true, workflows: [], justFinishedAwaitingReconciliationRef });
    const hook = renderDiscardableHook(useChatPageEffects, params);

    await hook.startSuspendedTransition({ ...params, isLoading: false });
    await hook.interruptWithUrgentUpdate();
    expect(justFinishedAwaitingReconciliationRef.current).toBe(false);
    await hook.finishTransition();

    expect(justFinishedAwaitingReconciliationRef.current).toBe(true);
  });

  it("keeps the displayed session as apply owner while a session switch is not committed", async () => {
    const sessionId = buildSessionId("owner-session-1");
    const applied = { accepted: true } as ReturnType<typeof commitSettledHistoryForApplyOwner>;
    vi.mocked(commitSettledHistoryForApplyOwner).mockReturnValue(applied);
    const ownerParams = {} as Parameters<typeof useSessionHistoryApplyOwner>[1];
    const hook = renderDiscardableHook(
      (id: typeof sessionId) => useSessionHistoryApplyOwner(id, ownerParams),
      sessionId,
    );
    expect(vi.mocked(registerRuntimeHistoryApplyOwner).mock.lastCall?.[0]).toBe(sessionId);
    const apply = vi.mocked(registerRuntimeHistoryApplyOwner).mock.lastCall?.[1];

    await hook.startSuspendedTransition(buildSessionId("owner-session-2"));
    await hook.interruptWithUrgentUpdate();

    expect(apply?.({} as never, {} as RuntimeHistoryApplyContext)).toBe(applied);
  });
});
