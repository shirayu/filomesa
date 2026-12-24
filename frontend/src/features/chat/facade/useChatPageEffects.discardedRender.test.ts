import { afterEach, describe, expect, it, vi } from "vitest";
import {
  type RuntimeHistoryApplyContext,
  registerRuntimeHistoryApplyOwner,
} from "@/features/chat/sessions/runtimeHistoryApplyOwner";
import { createAppliedAck } from "@/features/chat/sessions/runtimeReconciliationFacade.ack";
import { renderDiscardableHook } from "@/test/utils/discarded-render";
import { createInvalidPayload } from "@/test/utils/raw-boundary";
import {
  buildReconciliationEpisodeGeneration,
  buildSessionId,
  buildSessionRevision,
  buildSettlementGeneration,
} from "@/test/utils/semantic-type-builders";
import type { RuntimeHistorySettledResponse } from "@/types/api/types.gen";
import { createRemotePresentationIdentity } from "./remotePresentationContract";
import { useChatPageEffects } from "./useChatPageEffects";
import { createParams } from "./useChatPageEffects.session.fixtures";
import { commitSettledHistoryForApplyOwner } from "./useChatPageEffects.sessionHistory.applyOwner";
import { useSessionHistoryApplyOwner } from "./useChatPageEffects.sessionHistory.applyOwnerRegistration";

vi.mock("@/features/chat/sessions/runtimeHistoryApplyOwner", { spy: true });
vi.mock("./useChatPageEffects.sessionHistory.applyOwner", { spy: true });
vi.mock("@/features/chat/sessions/chatSessionService", () => ({
  chatSessionService: { saveSession: vi.fn() },
}));

const payload = createInvalidPayload<RuntimeHistorySettledResponse>({
  status: "settled",
  session_id: buildSessionId("owner-session-1"),
  revision: buildSessionRevision(1),
  settlement_generation: buildSettlementGeneration(1),
  selection: { kind: "empty" },
  messages: [],
  workflow_history: [],
});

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
    const context: RuntimeHistoryApplyContext = {
      reconciliationTriggerReason: "route",
      settledIdentity: createRemotePresentationIdentity(payload),
      episodeGeneration: buildReconciliationEpisodeGeneration(1),
    };
    const applied = createAppliedAck(context);
    vi.mocked(commitSettledHistoryForApplyOwner).mockReturnValue(applied);
    const ownerParams: Parameters<typeof useSessionHistoryApplyOwner>[1] = {
      ...createParams({ workflows: [] }),
      lastSyncedSessionKeyRef: { current: null },
    };
    const hook = renderDiscardableHook(
      (id: typeof sessionId) => useSessionHistoryApplyOwner(id, ownerParams),
      sessionId,
    );
    expect(vi.mocked(registerRuntimeHistoryApplyOwner).mock.lastCall?.[0]).toBe(sessionId);
    const apply = vi.mocked(registerRuntimeHistoryApplyOwner).mock.lastCall?.[1];

    await hook.startSuspendedTransition(buildSessionId("owner-session-2"));
    await hook.interruptWithUrgentUpdate();

    expect(apply?.(payload, context)).toBe(applied);
  });
});
