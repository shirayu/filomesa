import { describe, expect, it } from "vitest";
import { classifyTargetOrigin, destinationEvidenceForExpression } from "./widening";
import { expressionByText, type WideningFixtureFile, wideningFixtureProgramFromFiles } from "./widening-harness";

interface UnresolvedReferenceCase {
  readonly label: string;
  readonly targetType: string;
}

interface ConditionalOwnerGraphCase {
  readonly label: string;
  readonly sourceFiles: readonly WideningFixtureFile[];
}

const unresolvedReferenceCases: readonly UnresolvedReferenceCase[] = [
  { label: "metadata unavailable fixture sentinel", targetType: "MissingBoundary" },
  { label: "unsupported target fixture sentinel", targetType: "MissingTarget" },
  { label: "arbitrary unresolved name", targetType: "OtherMissing" },
];

const conditionalOwnerGraphCases: readonly ConditionalOwnerGraphCase[] = [
  {
    label: "non-contract alias name",
    sourceFiles: [
      {
        path: "sample.tsx",
        source:
          "type If<T> = T extends string ? string : never; declare function accept<T>(options: { role: If<T> }): void; function forward<T>(input: If<T>): void { accept({ role: input }); }",
      },
    ],
  },
  {
    label: "wrapped conditional alias",
    sourceFiles: [
      {
        path: "sample.tsx",
        source:
          "type If<T> = T extends string ? string : never; type Wrapped<T> = If<T>; declare function accept<T>(options: { role: Wrapped<T> }): void; function forward<T>(input: Wrapped<T>): void { accept({ role: input }); }",
      },
    ],
  },
  {
    label: "imported conditional alias",
    sourceFiles: [
      { path: "contracts.ts", source: "export type If<T> = T extends string ? string : never;" },
      {
        path: "sample.tsx",
        source:
          'import type { If } from "./contracts.js"; declare function accept<T>(options: { role: If<T> }): void; function forward<T>(input: If<T>): void { accept({ role: input }); }',
      },
    ],
  },
];

describe("TargetOrigin classifier rev4 regressions", () => {
  it.each(unresolvedReferenceCases)("does not trust unresolved reference $label", (testCase) => {
    const { checker, program, sourceFile } = wideningFixtureProgramFromFiles(
      [
        {
          path: "sample.tsx",
          source: `declare const selected: string; declare function accept(value: ${testCase.targetType}): void; accept(selected);`,
        },
      ],
      "sample.tsx",
    );
    const expression = expressionByText(sourceFile, "selected");
    const evidence = destinationEvidenceForExpression(expression, { checker, program });

    expect(evidence).toBeDefined();
    if (!evidence) return;
    expect(classifyTargetOrigin(evidence, { checker, program })).toEqual({ kind: "rejected", reason: "unresolved" });
  });

  it.each(conditionalOwnerGraphCases)("classifies conditional owner graph by symbol graph: $label", (testCase) => {
    const { checker, program, sourceFile } = wideningFixtureProgramFromFiles(testCase.sourceFiles, "sample.tsx");
    const expression = expressionByText(sourceFile, "input");
    const evidence = destinationEvidenceForExpression(expression, { checker, program });

    expect(evidence).toBeDefined();
    if (!evidence) return;
    expect(classifyTargetOrigin(evidence, { checker, program })).toEqual({
      kind: "rejected",
      reason: "future_conditional_owner_object_graph",
    });
  });
});
