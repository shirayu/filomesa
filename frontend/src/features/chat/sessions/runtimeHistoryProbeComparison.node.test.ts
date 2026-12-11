import { describe, expect, it } from "vitest";
import {
  buildDurationMilliseconds,
  buildSessionRevision,
  buildSettlementGeneration,
} from "@/test/utils/semantic-type-builders";
import { compareRuntimeHistoryProbe } from "./runtimeHistoryProbeComparison";

const localIdentity = {
  revision: buildSessionRevision(7),
  settlementGeneration: buildSettlementGeneration(11),
};

describe("compareRuntimeHistoryProbe", () => {
  it("accepts only a settled probe matching both accepted identity fields", () => {
    expect(
      compareRuntimeHistoryProbe(
        {
          status: "settled",
          revision: buildSessionRevision(7),
          settlement_generation: buildSettlementGeneration(11),
        },
        localIdentity,
      ),
    ).toEqual({ kind: "matching" });
  });

  it.each([
    {
      name: "revision",
      probe: {
        status: "settled",
        revision: buildSessionRevision(8),
        settlement_generation: buildSettlementGeneration(11),
      },
    },
    {
      name: "settlement generation",
      probe: {
        status: "settled",
        revision: buildSessionRevision(7),
        settlement_generation: buildSettlementGeneration(12),
      },
    },
  ])("requests reconciliation for a $name mismatch", ({ probe }) => {
    expect(compareRuntimeHistoryProbe(probe, localIdentity)).toEqual({ kind: "reconcile", reason: "mismatch" });
  });

  it.each([
    { name: "revision", local: { ...localIdentity, revision: null } },
    { name: "settlement generation", local: { ...localIdentity, settlementGeneration: null } },
  ])("requests reconciliation when local $name identity is unknown", ({ local }) => {
    expect(
      compareRuntimeHistoryProbe(
        {
          status: "settled",
          revision: buildSessionRevision(7),
          settlement_generation: buildSettlementGeneration(11),
        },
        local,
      ),
    ).toEqual({ kind: "reconcile", reason: "local-identity-unknown" });
  });

  it("requests reconciliation for an unsettled probe", () => {
    expect(
      compareRuntimeHistoryProbe(
        {
          status: "unsettled",
          retry_deadline_utc: new Date(Date.now() + 1_000).toISOString(),
          minimum_retry_after_ms: buildDurationMilliseconds(250),
        },
        localIdentity,
      ),
    ).toEqual({ kind: "reconcile", reason: "unsettled" });
  });

  it.each([
    { status: "settled", revision: buildSessionRevision(7) },
    { status: "unsettled", retry_deadline_utc: "invalid", minimum_retry_after_ms: 250 },
    { status: "unexpected" },
  ])("fails closed for an invalid probe contract", (probe) => {
    const decision = compareRuntimeHistoryProbe(probe, localIdentity);

    expect(decision.kind).toBe("contract-failure");
    if (decision.kind === "contract-failure") {
      expect(decision.cause).toMatch(/expected|invalid|required|received/i);
    }
  });

  it("includes validation field paths and reasons in a contract-failure decision", () => {
    const decision = compareRuntimeHistoryProbe({ status: "settled", revision: "invalid" }, localIdentity);

    expect(decision.kind).toBe("contract-failure");
    if (decision.kind === "contract-failure") {
      expect(decision.cause).toContain("'revision':");
      expect(decision.cause).toMatch(/revision.*expected/i);
    }
  });
});
