import ts from "@typescript/typescript6";
import { afterEach, describe, expect, it } from "vitest";
import {
  type BoundaryCandidateMetadata,
  type BoundaryMetadataResult,
  type ContextualTarget,
  type ContextualTargetSource,
  contextualTargetForExpression,
  type DestinationEvidence,
  debugExpressionWideningSummaryForExpression,
  destinationEvidenceForExpression,
  type ExpressionWideningCandidate,
  scanExpressionWideningCandidates,
  summarizeBoundaryMetadata,
  summarizeCandidate,
  summarizeExpressionWideningAnalysisResult,
  summarizeRejectedTarget,
  type TargetOrigin,
} from "./widening";
import { cleanupWideningFixtureTempDirs, expressionByText, wideningFixtureProgram } from "./widening-harness";

afterEach(cleanupWideningFixtureTempDirs);

const firstExpression = (sourceFile: ts.SourceFile): ts.Expression => {
  let found: ts.Expression | undefined;
  const visit = (node: ts.Node): void => {
    if (!found && ts.isExpression(node)) {
      found = node;
      return;
    }
    ts.forEachChild(node, visit);
  };
  visit(sourceFile);
  if (!found) throw new Error("expression was not found");
  return found;
};

describe("semantic type frontend expression widening scanner", () => {
  it("exposes the expression-first candidate contract", () => {
    const source: ContextualTargetSource = "spread_to_rest_argument";
    const target = {} as ContextualTarget;
    const boundary = {} as BoundaryCandidateMetadata;
    const candidate: ExpressionWideningCandidate = {
      boundary,
      expression: {} as ts.Expression,
      label: "argument 1",
      origin: "direct",
      target,
    };

    expect(source).toBe("spread_to_rest_argument");
    expect(candidate.origin).toBe("direct");
    expect(candidate.target).toBe(target);
    expect(candidate.boundary).toBe(boundary);
  });

  it("summarizes trusted origin and owner-leaf evidence for focused regressions", () => {
    const { checker, sourceFile } = wideningFixtureProgram("declare const source: string; const value = source;");
    const expression = firstExpression(sourceFile);
    const boundary: BoundaryCandidateMetadata = {
      kind: "call_parameter",
      callExpression: {} as ts.CallExpression,
      argumentIndex: 0,
    };
    const candidate: ExpressionWideningCandidate = {
      boundary,
      boundaryMetadata: {
        kind: "exact",
        metadata: {
          kind: "call_parameter",
          callExpression: {} as ts.CallExpression,
          argumentIndex: 0,
          parameterDeclaration: {} as ts.ParameterDeclaration,
        },
      },
      evidence: {
        leaf: {
          origin: "direct",
          typeNode: {} as ts.TypeNode,
          declaration: {} as ts.Declaration,
        },
        owner: {
          origin: "non_generic_alias",
          typeNode: {} as ts.TypeNode,
          declaration: {} as ts.Declaration,
        },
      },
      expression,
      label: "value initializer",
      origin: "non_generic_alias",
      target: {
        declaration: expression.parent as ts.Declaration,
        source: "variable_initializer",
        type: checker.getTypeAtLocation(expression),
      },
    };

    expect(summarizeCandidate(candidate)).toEqual({
      boundaryKind: "call_parameter",
      boundaryMetadata: { kind: "exact", boundaryKind: "call_parameter" },
      expressionText: "source",
      leafEvidence: "direct",
      origin: "non_generic_alias",
      ownerEvidence: "non_generic_alias",
      source: "variable_initializer",
    });
  });

  it("keeps target rejection and boundary metadata unavailable as separate summaries", () => {
    const { checker, sourceFile } = wideningFixtureProgram("declare const source: string; const value = source;");
    const expression = firstExpression(sourceFile);
    const evidence: DestinationEvidence = {
      expression,
      source: "object_property",
      targetType: checker.getTypeAtLocation(expression),
      objectProperty: expression.parent as ts.PropertyAssignment,
      propertySlot: { kind: "no_object_property_slot", reason: "unsupported_context" },
    };
    const targetOrigin: TargetOrigin = {
      kind: "rejected",
      reason: "future_generic_owner_object_graph",
    };
    const boundaryMetadata: BoundaryMetadataResult = {
      kind: "unavailable",
      reason: "nested_path",
    };

    expect(summarizeRejectedTarget(evidence, targetOrigin)).toEqual({
      expressionText: "source",
      reason: "future_generic_owner_object_graph",
      source: "object_property",
    });
    expect(summarizeBoundaryMetadata(boundaryMetadata)).toEqual({
      kind: "unavailable",
      reason: "nested_path",
    });
    expect(summarizeRejectedTarget(evidence, { kind: "trusted", origin: "direct" })).toBeUndefined();
  });

  it("maps rejected analysis results through the debug summary contract", () => {
    const { checker, sourceFile } = wideningFixtureProgram("declare const source: string; const value = source;");
    const expression = firstExpression(sourceFile);
    const evidence: DestinationEvidence = {
      expression,
      source: "call_argument",
      targetType: checker.getTypeAtLocation(expression),
      callExpression: expression.parent as ts.CallExpression,
      argumentIndex: 0,
      parameterSlot: { kind: "no_parameter_slot", reason: "unsupported_context" },
    };

    expect(
      summarizeExpressionWideningAnalysisResult({
        evidence,
        kind: "rejected",
        targetOrigin: { kind: "rejected", reason: "unsupported_context" },
      }),
    ).toEqual({
      kind: "rejected",
      summary: {
        expressionText: "source",
        reason: "unsupported_context",
        source: "call_argument",
      },
    });
  });

  it("returns no candidate when destination evidence is unresolved", () => {
    const { checker, program, sourceFile } = wideningFixtureProgram("const value = call(source);");

    expect(contextualTargetForExpression(firstExpression(sourceFile), { checker, program })).toBeUndefined();
  });

  it("normalizes missing destination evidence into a debug summary of kind none", () => {
    const { checker, program, sourceFile } = wideningFixtureProgram("const value = call(source);");

    expect(debugExpressionWideningSummaryForExpression(firstExpression(sourceFile), { checker, program })).toEqual({
      kind: "none",
    });
  });

  it("scans complete candidates without producing diagnostics", () => {
    const { checker, program, sourceFile } = wideningFixtureProgram(`
      declare const source: string;
      declare function call(value: string): void;
      const value = call(source);
    `);

    const candidates = scanExpressionWideningCandidates(sourceFile, { checker, program });
    expect(candidates).toHaveLength(1);
    expect(candidates[0]?.expression.getText()).toBe("source");
    expect(candidates[0]?.boundaryMetadata?.kind).toBe("exact");
  });

  it("connects extracted destination evidence to the candidate entrypoint", () => {
    const { checker, program, sourceFile } = wideningFixtureProgram(`
      declare const source: string;
      const value: string = source;
    `);
    const expression = expressionByText(sourceFile, "source");

    expect(destinationEvidenceForExpression(expression, { checker, program })?.source).toBe("variable_initializer");
    expect(contextualTargetForExpression(expression, { checker, program })?.expression).toBe(expression);
  });
});
