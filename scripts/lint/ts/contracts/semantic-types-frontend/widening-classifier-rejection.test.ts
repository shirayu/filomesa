import { afterEach, describe, expect, it } from "vitest";
import type { TargetRejectionReason } from "../closed-contract-widening/contracts.gen";
import { classifyTargetOrigin, destinationEvidenceForExpression } from "./widening";
import {
  allowWideningFixtureCallCount,
  cleanupWideningFixtureTempDirs,
  expressionByText,
  type WideningFixtureFile,
  wideningFixtureProgramFromFiles,
} from "./widening-harness";

// These matrices are 3 independent small fixed-case sets (9 + 4 + 10 cases x 4 destinations = 92 max), not
// a shared closed inventory: each case's alias/declaration source differs, so wideningFixtureProgramForGroups
// would add per-group directory bookkeeping for no shared benefit over the current one-Program-per-case cost.
allowWideningFixtureCallCount(100, "3 independent small fixed-case rejection matrices, not a shared inventory");

afterEach(cleanupWideningFixtureTempDirs);

type AliasWrapperDestination = "call" | "object" | "jsx" | "variable";

interface AliasWrapperCase {
  readonly label: string;
  readonly aliasSource: string;
  readonly selectedType: string;
  readonly expectedReason: TargetRejectionReason;
}

interface AliasUnownedShapeCase {
  readonly label: string;
  readonly aliasSource: string;
  readonly selectedType: string;
}

interface DeclarationKindCase {
  readonly label: string;
  readonly sourceFiles: readonly WideningFixtureFile[];
  readonly targetType: string;
  readonly selectedType: string;
}

const aliasWrapperCases: readonly AliasWrapperCase[] = [
  {
    label: "wrapped generic alias",
    aliasSource: "type Box<T> = T; type Alias = Box<string>;",
    selectedType: "string",
    expectedReason: "future_wrapped_generic_alias_graph",
  },
  {
    label: "parenthesized wrapped generic alias",
    aliasSource: "type Box<T> = T; type Alias = (Box<string>);",
    selectedType: "string",
    expectedReason: "future_wrapped_generic_alias_graph",
  },
  {
    label: "wrapped conditional alias",
    aliasSource: "type Conditional<T> = T extends string ? string : never; type Alias = Conditional<string>;",
    selectedType: "string",
    expectedReason: "future_wrapped_conditional_alias_graph",
  },
  {
    label: "parenthesized wrapped conditional alias",
    aliasSource: "type Conditional<T> = T extends string ? string : never; type Alias = (Conditional<string>);",
    selectedType: "string",
    expectedReason: "future_wrapped_conditional_alias_graph",
  },
  {
    label: "array alias",
    aliasSource: "type Alias = string[];",
    selectedType: "string[]",
    expectedReason: "future_direct_concrete_container_target",
  },
  {
    label: "parenthesized array alias",
    aliasSource: "type Alias = (string[]);",
    selectedType: "string[]",
    expectedReason: "future_direct_concrete_container_target",
  },
  {
    label: "tuple alias",
    aliasSource: "type Alias = [string];",
    selectedType: "[string]",
    expectedReason: "future_direct_concrete_container_target",
  },
  {
    label: "readonly tuple alias",
    aliasSource: "type Alias = readonly [string];",
    selectedType: "readonly [string]",
    expectedReason: "future_direct_concrete_container_target",
  },
  {
    label: "utility alias",
    aliasSource: 'interface Source { role: string; } type Alias = Pick<Source, "role">["role"];',
    selectedType: "string",
    expectedReason: "future_utility_type_graph",
  },
];

const aliasUnownedShapeCases: readonly AliasUnownedShapeCase[] = [
  {
    label: "keyof alias",
    aliasSource: "interface Source { role: string; } type Alias = keyof Source;",
    selectedType: '"role"',
  },
  {
    label: "intersection alias",
    aliasSource: "type Alias = string & { readonly __brand: unique symbol };",
    selectedType: "Alias",
  },
  {
    label: "template literal alias",
    aliasSource: "type Alias = `role:$" + "{string}`;",
    selectedType: "Alias",
  },
  {
    label: "type query alias",
    aliasSource: 'const schema = { role: "x" }; type Alias = typeof schema.role;',
    selectedType: "string",
  },
];

const declarationKindCases: readonly DeclarationKindCase[] = [
  {
    label: "interface",
    sourceFiles: [{ path: "sample.tsx", source: "interface Target { role: string }" }],
    targetType: "Target",
    selectedType: "Target",
  },
  {
    label: "class",
    sourceFiles: [{ path: "sample.tsx", source: "class Target { role!: string }" }],
    targetType: "Target",
    selectedType: "Target",
  },
  {
    label: "enum",
    sourceFiles: [{ path: "sample.tsx", source: 'enum Target { Role = "role" }' }],
    targetType: "Target",
    selectedType: "Target",
  },
  {
    label: "alias to interface",
    sourceFiles: [{ path: "sample.tsx", source: "interface TargetShape { role: string } type Target = TargetShape;" }],
    targetType: "Target",
    selectedType: "TargetShape",
  },
  {
    label: "alias to class",
    sourceFiles: [{ path: "sample.tsx", source: "class TargetShape { role!: string } type Target = TargetShape;" }],
    targetType: "Target",
    selectedType: "TargetShape",
  },
  {
    label: "nested alias to interface",
    sourceFiles: [
      {
        path: "sample.tsx",
        source: "interface TargetShape { role: string } type Middle = TargetShape; type Target = Middle;",
      },
    ],
    targetType: "Target",
    selectedType: "TargetShape",
  },
  {
    label: "namespace qualified interface",
    sourceFiles: [
      {
        path: "sample.tsx",
        source: "declare namespace Contracts { export interface Target { role: string } }",
      },
    ],
    targetType: "Contracts.Target",
    selectedType: "Contracts.Target",
  },
  {
    label: "imported interface",
    sourceFiles: [
      { path: "contracts.ts", source: "export interface ImportedTarget { role: string }" },
      { path: "sample.tsx", source: 'import type { ImportedTarget } from "./contracts.js";' },
    ],
    targetType: "ImportedTarget",
    selectedType: "ImportedTarget",
  },
  {
    label: "alias to imported interface",
    sourceFiles: [
      { path: "contracts.ts", source: "export interface ImportedTarget { role: string }" },
      {
        path: "sample.tsx",
        source: 'import type { ImportedTarget } from "./contracts.js"; type Target = ImportedTarget;',
      },
    ],
    targetType: "Target",
    selectedType: "ImportedTarget",
  },
];

const aliasWrapperFixture = (
  destination: AliasWrapperDestination,
  testCase: AliasWrapperCase,
): readonly WideningFixtureFile[] => {
  const prefix = `${testCase.aliasSource} declare const selected: ${testCase.selectedType};`;
  if (destination === "call") {
    return [{ path: "sample.tsx", source: `${prefix} declare function accept(value: Alias): void; accept(selected);` }];
  }
  if (destination === "object") {
    return [
      {
        path: "sample.tsx",
        source: `${prefix} declare function accept(options: { role: Alias }): void; accept({ role: selected });`,
      },
    ];
  }
  if (destination === "jsx") {
    return [
      {
        path: "sample.tsx",
        source: `
          declare namespace JSX { interface IntrinsicElements { [name: string]: any; } }
          ${prefix}
          declare function Component(props: { value: Alias }): any;
          <Component value={selected} />;
        `,
      },
    ];
  }
  return [{ path: "sample.tsx", source: `${prefix} const value: Alias = selected;` }];
};

const appendToEntryFile = (files: readonly WideningFixtureFile[], suffix: string): readonly WideningFixtureFile[] => {
  const hasEntry = files.some((file) => file.path === "sample.tsx");
  if (!hasEntry) return [...files, { path: "sample.tsx", source: suffix }];
  return files.map((file) => (file.path === "sample.tsx" ? { ...file, source: `${file.source} ${suffix}` } : file));
};

const declarationKindFixture = (
  destination: AliasWrapperDestination,
  testCase: DeclarationKindCase,
): readonly WideningFixtureFile[] => {
  const selected = `declare const selected: ${testCase.selectedType};`;
  if (destination === "call") {
    return appendToEntryFile(
      testCase.sourceFiles,
      `${selected} declare function accept(value: ${testCase.targetType}): void; accept(selected);`,
    );
  }
  if (destination === "object") {
    return appendToEntryFile(
      testCase.sourceFiles,
      `${selected} declare function accept(options: { role: ${testCase.targetType} }): void; accept({ role: selected });`,
    );
  }
  if (destination === "jsx") {
    return appendToEntryFile(
      testCase.sourceFiles,
      `
        declare namespace JSX { interface IntrinsicElements { [name: string]: any; } }
        ${selected}
        declare function Component(props: { value: ${testCase.targetType} }): any;
        <Component value={selected} />;
      `,
    );
  }
  return appendToEntryFile(testCase.sourceFiles, `${selected} const value: ${testCase.targetType} = selected;`);
};

describe("TargetOrigin classifier rejection", () => {
  it.each(
    (["call", "object", "jsx", "variable"] as const).flatMap((destination) =>
      aliasWrapperCases.map((testCase) => [destination, testCase] as const),
    ),
  )("does not trust %s target through %s", (destination, testCase) => {
    const { checker, program, sourceFile } = wideningFixtureProgramFromFiles(
      aliasWrapperFixture(destination, testCase),
      "sample.tsx",
    );
    const expression = expressionByText(sourceFile, "selected");
    const evidence = destinationEvidenceForExpression(expression, { checker, program });

    expect(evidence).toBeDefined();
    if (!evidence) return;
    expect(classifyTargetOrigin(evidence, { checker, program })).toEqual({
      kind: "rejected",
      reason: testCase.expectedReason,
    });
  });

  it.each(
    (["call", "object", "jsx", "variable"] as const).flatMap((destination) =>
      aliasUnownedShapeCases.map((testCase) => [destination, testCase] as const),
    ),
  )("does not trust unowned alias RHS shape %s through %s", (destination, testCase) => {
    const { checker, program, sourceFile } = wideningFixtureProgramFromFiles(
      aliasWrapperFixture(destination, { ...testCase, expectedReason: "unsupported_context" }),
      "sample.tsx",
    );
    const expression = expressionByText(sourceFile, "selected");
    const evidence = destinationEvidenceForExpression(expression, { checker, program });

    expect(evidence).toBeDefined();
    if (!evidence) return;
    expect(classifyTargetOrigin(evidence, { checker, program }).kind).toBe("rejected");
  });

  it.each(
    (["call", "object", "jsx", "variable"] as const).flatMap((destination) =>
      declarationKindCases.map((testCase) => [destination, testCase] as const),
    ),
  )("does not trust resolved declaration kind %s through %s", (destination, testCase) => {
    const { checker, program, sourceFile } = wideningFixtureProgramFromFiles(
      declarationKindFixture(destination, testCase),
      "sample.tsx",
    );
    const expression = expressionByText(sourceFile, "selected");
    const evidence = destinationEvidenceForExpression(expression, { checker, program });

    expect(evidence).toBeDefined();
    if (!evidence) return;
    expect(classifyTargetOrigin(evidence, { checker, program }).kind).toBe("rejected");
  });

  it.each([
    {
      label: "local non-generic alias shadowing a stdlib utility type name is trusted, not utility-rejected",
      source: "export {}; type Omit = string; declare const selected: Omit; const value: Omit = selected;",
      expected: { kind: "trusted", origin: "non_generic_alias" },
    },
    {
      label: "local generic alias shadowing a stdlib utility type name is future_generic_alias_graph",
      source:
        "export {}; type Pick<T, K> = T; declare const selected: Pick<string, never>; " +
        "const value: Pick<string, never> = selected;",
      expected: { kind: "rejected", reason: "future_generic_alias_graph" },
    },
    {
      label: "the real stdlib Pick utility type is still future_utility_type_graph",
      source:
        'interface Source { role: string; } type Alias = Pick<Source, "role">["role"]; ' +
        "declare const selected: Alias; const value: Alias = selected;",
      expected: { kind: "rejected", reason: "future_utility_type_graph" },
    },
    {
      label: "an unresolved type reference falls through to unresolved, not trusted",
      source:
        "declare const selected: DoesNotExist; declare function accept(value: DoesNotExist): void; " +
        "accept(selected);",
      expected: { kind: "rejected", reason: "unresolved" },
    },
  ] as const)("$label", ({ source, expected }) => {
    const { checker, program, sourceFile } = wideningFixtureProgramFromFiles(
      [{ path: "sample.tsx", source }],
      "sample.tsx",
    );
    const expression = expressionByText(sourceFile, "selected");
    const evidence = destinationEvidenceForExpression(expression, { checker, program });

    expect(evidence).toBeDefined();
    if (!evidence) return;
    expect(classifyTargetOrigin(evidence, { checker, program })).toEqual(expected);
  });
});
