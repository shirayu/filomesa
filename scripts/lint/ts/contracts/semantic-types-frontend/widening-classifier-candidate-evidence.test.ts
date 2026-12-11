import { readFileSync } from "node:fs";
import { join } from "node:path";
import ts from "@typescript/typescript6";
import { afterAll, describe, expect, it } from "vitest";
import { RESOLVER_INVENTORY_ROWS } from "../closed-contract-widening/inventory";
import {
  classifyTargetOrigin,
  destinationEvidenceForExpression,
  expressionWideningAnalysisForExpression,
} from "./widening";
import { candidateForTrustedEvidence } from "./widening-candidate";
import {
  assertObjectCandidateEvidenceField,
  OBJECT_CANDIDATE_EVIDENCE_EXPECTATIONS,
} from "./widening-candidate-oracles.test-support";
import { type ExtractorRowOracle, rowOracles } from "./widening-extractor-oracles.test-support";
import {
  cleanupWideningFixtureTempDirs,
  expressionByText,
  wideningFixtureProgramForGroups,
  wideningFixtureProgramFromFiles,
} from "./widening-harness";

afterAll(cleanupWideningFixtureTempDirs);

const expressionForOracle = (sourceFile: ts.SourceFile, oracle: ExtractorRowOracle): ts.Expression => {
  if (oracle.selectedExpressionOccurrence === undefined) return expressionByText(sourceFile, oracle.selectedExpression);
  const matches: ts.Expression[] = [];
  const visit = (node: ts.Node): void => {
    const isDeclarationName =
      ts.isIdentifier(node) &&
      (ts.isVariableDeclaration(node.parent) || ts.isFunctionDeclaration(node.parent) || ts.isParameter(node.parent)) &&
      node.parent.name === node;
    if (ts.isExpression(node) && !isDeclarationName && node.getText() === oracle.selectedExpression) matches.push(node);
    ts.forEachChild(node, visit);
  };
  visit(sourceFile);
  const expression = matches[oracle.selectedExpressionOccurrence];
  if (!expression) throw new Error(`missing expression ${oracle.selectedExpression}`);
  return expression;
};

const objectFixture = (scenarioId: string) => {
  const oracle = rowOracles[scenarioId];
  if (!oracle) throw new Error(`missing object oracle for ${scenarioId}`);
  const fixture = wideningFixtureProgramFromFiles(oracle.sourceFiles, oracle.entryFilePath ?? "sample.tsx");
  return { ...fixture, expression: expressionForOracle(fixture.sourceFile, oracle) };
};

const objectCandidateEvidencePrograms = wideningFixtureProgramForGroups(
  Object.keys(OBJECT_CANDIDATE_EVIDENCE_EXPECTATIONS).map((scenarioId) => {
    const oracle = rowOracles[scenarioId];
    if (!oracle) throw new Error(`missing object oracle for ${scenarioId}`);
    return { groupId: scenarioId, files: oracle.sourceFiles, entryFilePath: oracle.entryFilePath ?? "sample.tsx" };
  }),
);

const nonObjectCandidateRows = RESOLVER_INVENTORY_ROWS.filter(
  (row) => !(String(row.scenario.id) in OBJECT_CANDIDATE_EVIDENCE_EXPECTATIONS),
);
const nonObjectCandidatePrograms = wideningFixtureProgramForGroups(
  nonObjectCandidateRows.map((row) => {
    const oracle = rowOracles[String(row.scenario.id)];
    if (!oracle) throw new Error(`missing row oracle for ${String(row.scenario.id)}`);
    return {
      groupId: String(row.scenario.id),
      files: oracle.sourceFiles,
      entryFilePath: oracle.entryFilePath ?? "sample.tsx",
    };
  }),
);

describe("classifier-owned candidate evidence", () => {
  it.each(Object.entries(OBJECT_CANDIDATE_EVIDENCE_EXPECTATIONS))(
    "classifies owner and leaf once for %s",
    (scenarioId, expectation) => {
      const shared = objectCandidateEvidencePrograms.get(scenarioId);
      if (!shared) throw new Error(`missing shared program for ${scenarioId}`);
      const oracle = rowOracles[scenarioId];
      if (!oracle) throw new Error(`missing object oracle for ${scenarioId}`);
      const { checker, program, sourceFile } = shared;
      const expression = expressionForOracle(sourceFile, oracle);
      const evidence = destinationEvidenceForExpression(expression, { checker, program });
      expect(evidence?.source).toBe("object_property");
      if (evidence?.source !== "object_property") return;
      const classification = classifyTargetOrigin(evidence, { checker, program });
      expect(classification.kind).toBe("trusted");
      if (classification.kind !== "trusted") return;
      assertObjectCandidateEvidenceField("owner", classification.candidateEvidence, evidence, expectation);
      assertObjectCandidateEvidenceField("leaf", classification.candidateEvidence, evidence, expectation);
    },
  );

  it("keeps unavailable nested provenance absent instead of synthesizing it", () => {
    const { checker, program, expression } = objectFixture("nested-object-path");
    const evidence = destinationEvidenceForExpression(expression, { checker, program });
    expect(evidence?.source).toBe("object_property");
    if (evidence?.source !== "object_property") return;
    const classification = classifyTargetOrigin(evidence, { checker, program });
    expect(classification).toMatchObject({ kind: "trusted", origin: "direct" });
    if (classification.kind !== "trusted") return;
    expect(classification.candidateEvidence).toBeUndefined();
  });

  it("fails closed when exact object composition receives no classifier provenance", () => {
    const { checker, program, expression } = objectFixture("imported-alias-object-property");
    const evidence = destinationEvidenceForExpression(expression, { checker, program });
    expect(evidence?.source).toBe("object_property");
    if (evidence?.source !== "object_property") return;
    expect(candidateForTrustedEvidence(evidence, { kind: "trusted", origin: "non_generic_alias" })).toBeUndefined();
  });

  it.each(nonObjectCandidateRows.map((row) => [row.scenario.id, row] as const))(
    "does not attach candidate evidence outside the closed object set for %s",
    (_id, row) => {
      const oracle = rowOracles[String(row.scenario.id)];
      if (!oracle) throw new Error(`missing row oracle for ${String(row.scenario.id)}`);
      const shared = nonObjectCandidatePrograms.get(String(row.scenario.id));
      if (!shared) throw new Error(`missing shared program for ${String(row.scenario.id)}`);
      const expression = expressionForOracle(shared.sourceFile, oracle);
      const evidence = destinationEvidenceForExpression(expression, {
        checker: shared.checker,
        program: shared.program,
      });
      if (!evidence) return;
      const classification = classifyTargetOrigin(evidence, { checker: shared.checker, program: shared.program });
      if (classification.kind === "trusted") expect(classification.candidateEvidence).toBeUndefined();
    },
  );

  it("detects semantic, missing, swapped, and detached provenance mutations", () => {
    const fixture = objectFixture("imported-alias-object-property");
    const detached = objectFixture("imported-alias-object-property");
    const evidence = destinationEvidenceForExpression(fixture.expression, {
      checker: fixture.checker,
      program: fixture.program,
    });
    const analysis = expressionWideningAnalysisForExpression(fixture.expression, {
      checker: fixture.checker,
      program: fixture.program,
    });
    const detachedAnalysis = expressionWideningAnalysisForExpression(detached.expression, {
      checker: detached.checker,
      program: detached.program,
    });
    const expectation = OBJECT_CANDIDATE_EVIDENCE_EXPECTATIONS["imported-alias-object-property"];
    expect(evidence?.source).toBe("object_property");
    expect(analysis.kind).toBe("candidate");
    expect(detachedAnalysis.kind).toBe("candidate");
    if (
      evidence?.source !== "object_property" ||
      analysis.kind !== "candidate" ||
      detachedAnalysis.kind !== "candidate"
    )
      return;
    const actual = analysis.candidate.evidence;
    const detachedEvidence = detachedAnalysis.candidate.evidence;
    if (!actual || !detachedEvidence) throw new Error("missing trusted object evidence");
    expect(() => assertObjectCandidateEvidenceField("owner", undefined, evidence, expectation)).toThrow();
    expect(() => assertObjectCandidateEvidenceField("leaf", undefined, evidence, expectation)).toThrow();
    expect(() =>
      assertObjectCandidateEvidenceField(
        "owner",
        { ...actual, owner: { ...actual.owner, origin: "non_generic_alias" } },
        evidence,
        expectation,
      ),
    ).toThrow();
    expect(() =>
      assertObjectCandidateEvidenceField("owner", { owner: actual.leaf, leaf: actual.owner }, evidence, expectation),
    ).toThrow();
    expect(() =>
      assertObjectCandidateEvidenceField(
        "leaf",
        { ...actual, leaf: { ...actual.leaf, origin: "direct" } },
        evidence,
        expectation,
      ),
    ).toThrow();
    expect(() => assertObjectCandidateEvidenceField("owner", detachedEvidence, evidence, expectation)).toThrow();
    expect(() => assertObjectCandidateEvidenceField("leaf", detachedEvidence, evidence, expectation)).toThrow();
  });

  it("keeps checker-backed classification out of candidate composition", () => {
    const source = readFileSync(
      join(process.cwd(), "scripts/lint/ts/contracts/semantic-types-frontend/widening-candidate.ts"),
      "utf8",
    );
    // regex: justified - asserts a stable source or runtime contract in a test
    expect(source).not.toMatch(/classifyTypeNode|trustedCandidateEvidenceForEvidence/);
    // regex: justified - asserts a stable source or runtime contract in a test
    expect(source.match(/classifyTargetOrigin\(evidence, context\)/g)).toHaveLength(1);
  });
});
