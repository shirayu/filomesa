import { afterAll, describe, expect, it } from "vitest";
import {
  destinationEvidenceForExpression,
  expressionWideningAnalysisForExpression,
  scanExpressionWideningCandidates,
} from "./widening";
import {
  assertCompleteCandidate,
  CANDIDATE_FIELD_ASSERTIONS,
  expressionByOracle,
} from "./widening-candidate-assertions.test-support";
import {
  assertObjectCandidateEvidenceField,
  OBJECT_CANDIDATE_EVIDENCE_EXPECTATIONS,
} from "./widening-candidate-oracles.test-support";
import { rowOracles } from "./widening-extractor-oracles.test-support";
import { cleanupWideningFixtureTempDirs, expressionByText, wideningFixtureProgramFromFiles } from "./widening-harness";

afterAll(cleanupWideningFixtureTempDirs);

describe("complete expression widening candidate integrity", () => {
  it("does not replace an imported interface owner with its alias leaf origin", () => {
    const oracle = rowOracles["imported-alias-object-property"];
    if (!oracle) throw new Error("missing oracle for imported-alias-object-property");
    const { checker, program, sourceFile } = wideningFixtureProgramFromFiles(
      oracle.sourceFiles,
      oracle.entryFilePath ?? "sample.tsx",
    );
    const expression = expressionByOracle(sourceFile, oracle);
    const evidence = destinationEvidenceForExpression(expression, { checker, program });
    const analysis = expressionWideningAnalysisForExpression(expression, { checker, program });

    expect(evidence?.source).toBe("object_property");
    expect(analysis.kind).toBe("candidate");
    if (evidence?.source !== "object_property" || analysis.kind !== "candidate") return;
    const expectation = OBJECT_CANDIDATE_EVIDENCE_EXPECTATIONS["imported-alias-object-property"];
    assertObjectCandidateEvidenceField("owner", analysis.candidate.evidence, evidence, expectation);
    assertObjectCandidateEvidenceField("leaf", analysis.candidate.evidence, evidence, expectation);
  });

  it("preserves exact metadata through source-file traversal", () => {
    const { checker, program, sourceFile } = wideningFixtureProgramFromFiles(
      [
        {
          path: "sample.tsx",
          source: "declare const selected: string; declare function accept(value: string): void; accept(selected);",
        },
      ],
      "sample.tsx",
    );
    const expression = expressionByText(sourceFile, "selected");
    const candidate = scanExpressionWideningCandidates(sourceFile, { checker, program }).find(
      (item) => item.expression === expression,
    );

    expect(candidate?.boundaryMetadata?.kind).toBe("exact");
    if (candidate?.boundaryMetadata?.kind !== "exact") return;
    expect(candidate.boundaryMetadata.metadata.kind).toBe("call_parameter");
  });

  it("fails required-field checks for missing fields and same-text AST replacements", () => {
    const fixture = wideningFixtureProgramFromFiles(
      [{ path: "sample.tsx", source: "declare const selected: string; const value: string = selected;" }],
      "sample.tsx",
    );
    const expression = expressionByText(fixture.sourceFile, "selected");
    const evidence = destinationEvidenceForExpression(expression, {
      checker: fixture.checker,
      program: fixture.program,
    });
    const analysis = expressionWideningAnalysisForExpression(expression, {
      checker: fixture.checker,
      program: fixture.program,
    });
    const detached = wideningFixtureProgramFromFiles(
      [{ path: "sample.tsx", source: "declare const selected: string; const value: string = selected;" }],
      "sample.tsx",
    );
    const detachedExpression = expressionByText(detached.sourceFile, "selected");

    expect(evidence).toBeDefined();
    expect(analysis.kind).toBe("candidate");
    if (!evidence || analysis.kind !== "candidate") return;
    expect(() =>
      assertCompleteCandidate({ ...analysis.candidate, label: "call_argument" }, evidence, ["label"]),
    ).toThrow();
    expect(() =>
      assertCompleteCandidate(
        { ...analysis.candidate, target: { ...analysis.candidate.target, typeNode: undefined } },
        evidence,
        ["target.typeNode"],
      ),
    ).toThrow();
    expect(() =>
      assertCompleteCandidate({ ...analysis.candidate, expression: detachedExpression }, evidence, ["expression"]),
    ).toThrow();
    expect(() => {
      const assertion = Object.entries(CANDIDATE_FIELD_ASSERTIONS).find(([key]) => key === "unknown.field")?.[1];
      if (!assertion) {
        throw new Error("missing candidate field assertion");
      }
      assertion({ candidate: analysis.candidate, evidence });
    }).toThrow();
  });

  it("fails exact metadata identity checks for a same-text declaration from another AST", () => {
    const source = "declare const selected: string; declare function accept(value: string): void; accept(selected);";
    const fixture = wideningFixtureProgramFromFiles([{ path: "sample.tsx", source }], "sample.tsx");
    const detached = wideningFixtureProgramFromFiles([{ path: "sample.tsx", source }], "sample.tsx");
    const expression = expressionByText(fixture.sourceFile, "selected");
    const detachedExpression = expressionByText(detached.sourceFile, "selected");
    const evidence = destinationEvidenceForExpression(expression, {
      checker: fixture.checker,
      program: fixture.program,
    });
    const detachedEvidence = destinationEvidenceForExpression(detachedExpression, {
      checker: detached.checker,
      program: detached.program,
    });
    const analysis = expressionWideningAnalysisForExpression(expression, {
      checker: fixture.checker,
      program: fixture.program,
    });

    expect(evidence?.source).toBe("call_argument");
    expect(detachedEvidence?.source).toBe("call_argument");
    expect(analysis.kind).toBe("candidate");
    if (
      evidence?.source !== "call_argument" ||
      detachedEvidence?.source !== "call_argument" ||
      detachedEvidence.parameterSlot.kind !== "exact_parameter_slot" ||
      analysis.kind !== "candidate" ||
      analysis.candidate.boundaryMetadata?.kind !== "exact" ||
      analysis.candidate.boundaryMetadata.metadata.kind !== "call_parameter"
    )
      return;
    const candidate = {
      ...analysis.candidate,
      boundaryMetadata: {
        kind: "exact" as const,
        metadata: {
          ...analysis.candidate.boundaryMetadata.metadata,
          parameterDeclaration: detachedEvidence.parameterSlot.parameterDeclaration,
        },
      },
    };

    expect(() =>
      assertCompleteCandidate(candidate, evidence, ["boundaryMetadata.metadata.parameterDeclaration"]),
    ).toThrow();
  });
});
