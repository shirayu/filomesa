import { describe, expect, it } from "vitest";
import {
  REMOTE_PRESENTATION_SAFE_CASES,
  REMOTE_PRESENTATION_UNSAFE_CASES,
  REMOTE_PRESENTATION_UNSAFE_REASON_KINDS,
  type RemotePresentationUnsafeReasonKind,
} from "./remotePresentationContract";
import { evaluateRemotePresentationGate } from "./remotePresentationGate";

describe("evaluateRemotePresentationGate", () => {
  it("forces unsafe-non-effect-pending for every documented unsafe reason regardless of graph/scroll", () => {
    for (const unsafeCase of REMOTE_PRESENTATION_UNSAFE_CASES) {
      for (const graphShape of ["initial-hydration", "identity-preserving-descendant-append", "other"] as const) {
        for (const scrollFollowing of [true, false]) {
          expect(
            evaluateRemotePresentationGate({
              unsafeReasons: new Set([unsafeCase.unsafeReasonKind]),
              graphShape,
              scrollFollowing,
            }),
          ).toBe(unsafeCase.outcome);
        }
      }
    }
  });

  it("forces unsafe-non-effect-pending when multiple unsafe reasons are present simultaneously", () => {
    const allReasons = new Set<RemotePresentationUnsafeReasonKind>(REMOTE_PRESENTATION_UNSAFE_REASON_KINDS);
    expect(
      evaluateRemotePresentationGate({
        unsafeReasons: allReasons,
        graphShape: "identity-preserving-descendant-append",
        scrollFollowing: true,
      }),
    ).toBe("unsafe-non-effect-pending");
  });

  it("matches the fixture's graph/scroll outcome for every safe combination", () => {
    for (const safeCase of REMOTE_PRESENTATION_SAFE_CASES) {
      expect(
        evaluateRemotePresentationGate({
          unsafeReasons: new Set(),
          graphShape: safeCase.graphShape,
          scrollFollowing: safeCase.scrollFollowing,
        }),
      ).toBe(safeCase.outcome);
    }
  });

  it("applies only initial hydration or descendant append while following", () => {
    for (const safeCase of REMOTE_PRESENTATION_SAFE_CASES) {
      const expected =
        safeCase.scrollFollowing && safeCase.graphShape !== "other"
          ? "immediate-apply-no-indicator"
          : "pending-with-apply-affordance";
      expect(evaluateRemotePresentationGate({ unsafeReasons: new Set(), ...safeCase })).toBe(expected);
    }
  });
});
