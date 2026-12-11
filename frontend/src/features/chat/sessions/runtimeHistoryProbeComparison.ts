import { zRuntimeHistoryProbeSettled, zRuntimeHistoryProbeUnsettled } from "@/types/api/zod.gen";
import { formatZodIssuesForSafeDetail } from "@/types/errors";
import type { SessionRevision, SettlementGeneration } from "@/types/semantic-types.gen";

export interface RuntimeHistoryProbeLocalIdentity {
  revision: SessionRevision | null;
  settlementGeneration: SettlementGeneration | null;
}

export type RuntimeHistoryProbeDecision =
  | { kind: "matching" }
  | { kind: "reconcile"; reason: "local-identity-unknown" | "mismatch" | "unsettled" }
  | { kind: "contract-failure"; cause: string };

/**
 * Validates the lightweight probe and compares it with the last accepted apply identity.
 * The probe is comparison input only and never carries apply authority.
 */
export const compareRuntimeHistoryProbe = (
  raw: unknown,
  local: RuntimeHistoryProbeLocalIdentity,
): RuntimeHistoryProbeDecision => {
  const settled = zRuntimeHistoryProbeSettled.safeParse(raw);
  if (settled.success) {
    if (local.revision === null || local.settlementGeneration === null) {
      return { kind: "reconcile", reason: "local-identity-unknown" };
    }
    if (settled.data.revision !== local.revision || settled.data.settlement_generation !== local.settlementGeneration) {
      return { kind: "reconcile", reason: "mismatch" };
    }
    return { kind: "matching" };
  }

  const unsettled = zRuntimeHistoryProbeUnsettled.safeParse(raw);
  if (unsettled.success) {
    return { kind: "reconcile", reason: "unsettled" };
  }
  return {
    kind: "contract-failure",
    cause: [
      "Runtime history probe failed closed validation",
      `settled:\n${formatZodIssuesForSafeDetail(settled.error.issues)}`,
      `unsettled:\n${formatZodIssuesForSafeDetail(unsettled.error.issues)}`,
    ].join("\n"),
  };
};
