import type { RuntimeHistoryProbeDecision } from "@/features/chat/sessions/runtimeHistoryProbeComparison";

export const logRuntimeHistoryProbeDecision = (decision: RuntimeHistoryProbeDecision): void => {
  if (decision.kind === "contract-failure") {
    console.error("Runtime history probe contract failure:", decision.cause);
  }
};
