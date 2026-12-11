/**
 * Required audit scenario oracle for the closed contract widening inventory.
 *
 * `REQUIRED_AUDIT_SCENARIOS` is generated from
 * `scripts/packages/closed_contract_widening/required_scenarios.py`, which is
 * transcribed independently from the stable acceptance contract and review findings.
 * It does not import from, and is not generated
 * from, the actual inventory (`inventory-rows.ts`) or its
 * row builders, so a scenario silently missing from both sides at once cannot make
 * this file agree with the actual inventory by construction.
 */
import type { BoundaryMetadataUnavailableReason } from "./contracts.gen";
import type { RequiredAuditScenarioId, RequiredScenarioSource } from "./required-scenarios.gen";

export type {
  RequiredAuditScenario,
  RequiredAuditScenarioId,
  RequiredScenarioSource,
} from "./required-scenarios.gen";
export {
  REQUIRED_AUDIT_SCENARIOS as REQUIRED_AUDIT_SCENARIO_ROWS,
  requiredAuditScenarioId,
} from "./required-scenarios.gen";

export const INTENTIONALLY_REMOVED_AUDIT_SCENARIOS: readonly {
  readonly id: RequiredAuditScenarioId;
  readonly reason: string;
}[] = [];

export const INTENTIONALLY_CHANGED_AUDIT_SCENARIO_SOURCES: readonly {
  readonly id: RequiredAuditScenarioId;
  readonly expectedSources: readonly RequiredScenarioSource[];
  readonly reason: string;
}[] = [];

export const INTENTIONALLY_UNUSED_BOUNDARY_METADATA_UNAVAILABLE_REASONS: readonly {
  readonly reason: BoundaryMetadataUnavailableReason;
  readonly note: string;
}[] = [
  {
    reason: "not_boundary_context",
    note: "No structurally distinct extractor fixture uses this reason; no-boundary supported rows remain not_applicable.",
  },
  {
    reason: "unresolved",
    note: "The classifier rejects unresolved target proof; unresolved boundary metadata needs future trusted target evidence.",
  },
];
