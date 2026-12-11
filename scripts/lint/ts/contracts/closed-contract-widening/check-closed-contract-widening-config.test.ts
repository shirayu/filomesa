import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import { afterEach, describe, expect, it } from "vitest";
import { checkFrontendUsage } from "../semantic-types-frontend/check-semantic-types-frontend";
import { setupTestRoot, teardownTestRoot } from "../semantic-types-frontend/test-helpers";
import {
  boundaryRegistryMatchForCandidate,
  expressionWideningAnalysisForExpression,
} from "../semantic-types-frontend/widening";
import { validateClosedContractWideningConfig } from "../semantic-types-frontend/widening-boundary-config";
import { resolveBoundaryRegistry } from "../semantic-types-frontend/widening-boundary-registry";
import {
  allowWideningFixtureCallCount,
  cleanupWideningFixtureTempDirs,
  wideningFixtureProgramFromFiles,
} from "../semantic-types-frontend/widening-harness";
import { runCheckForValues } from "./check-closed-contract-widening-config";

// fixtureWithSelectors is called from several independent config-owner tests; each needs its own Program
// since the tests assert on selector/config matching against a fixed fixture, not a shared row inventory.
allowWideningFixtureCallCount(15, "independent config owner test cases, not a shared inventory");

afterEach(cleanupWideningFixtureTempDirs);

const VALID_CONFIG = {
  schema_version: 1,
  diagnostic_codes: {
    CCW000: "closed contract widened to a raw primitive target",
  },
  boundaries: [
    {
      kind: "function_parameter",
      source_file: "sample.tsx",
      declaration_name: "accept",
      parameter_name: "registered",
      reason: "serialization accepts a raw role value",
    },
    {
      kind: "object_property",
      source_file: "sample.tsx",
      owner_type_name: "Input",
      property_name: "registered",
      reason: "wire payload accepts a raw role value",
    },
    {
      kind: "jsx_prop",
      source_file: "sample.tsx",
      component_name: "Component",
      prop_name: "registered",
      reason: "display adapter accepts a raw role value",
    },
  ],
  exemption_reasons: {
    minimum_length: 12,
    forbidden_terms: ["todo", "temporary"],
  },
} as const;

const SOURCE = [
  "declare namespace JSX { interface Element {} interface IntrinsicElements {} }",
  "declare const selected: string;",
  "declare function accept(registered: string, sibling: string): void;",
  "interface Input { registered: string; sibling: string }",
  "declare function acceptObject(input: Input): void;",
  "interface Props { registered: string; sibling: string }",
  "declare function Component(props: Props): JSX.Element;",
  "accept(selected, selected);",
  "acceptObject({ registered: selected, sibling: selected });",
  "<Component registered={selected} sibling={selected} />;",
].join("\n");

const fixtureWithSelectors = () => {
  const fixture = wideningFixtureProgramFromFiles([{ path: "sample.tsx", source: SOURCE }], "sample.tsx");
  const rootDir = path.dirname(fixture.sourceFile.fileName);
  const validation = validateClosedContractWideningConfig(VALID_CONFIG);
  if (!validation.config) throw new Error(validation.problems.join("\n"));
  return { fixture, rootDir, config: validation.config };
};

const selectedExpressions = (sourceFile: ts.SourceFile): ts.Expression[] => {
  const expressions: ts.Expression[] = [];
  const visit = (node: ts.Node): void => {
    const declarationName =
      ts.isIdentifier(node) &&
      (ts.isVariableDeclaration(node.parent) || ts.isFunctionDeclaration(node.parent) || ts.isParameter(node.parent)) &&
      node.parent.name === node;
    if (ts.isExpression(node) && node.getText() === "selected" && !declarationName) expressions.push(node);
    ts.forEachChild(node, visit);
  };
  visit(sourceFile);
  return expressions;
};

describe("closed contract widening config owner check", () => {
  it("validates and resolves all runtime selector kinds to matcher identities", () => {
    const { config, fixture, rootDir } = fixtureWithSelectors();
    expect(runCheckForValues(VALID_CONFIG, {}, fixture.program, rootDir)).toEqual([]);
    const resolution = resolveBoundaryRegistry(config, fixture.program, rootDir);
    expect(resolution.kind).toBe("valid");
    if (resolution.kind !== "valid") return;
    expect(resolution.registry.selectors.map((selector) => selector.kind)).toEqual([
      "function_parameter",
      "object_property",
      "jsx_prop",
    ]);

    const expressions = selectedExpressions(fixture.sourceFile);
    const registeredExpressions = [expressions[0], expressions[2], expressions[4]];
    for (const expression of registeredExpressions) {
      if (!expression) throw new Error("registered boundary expression is missing");
      const analysis = expressionWideningAnalysisForExpression(expression, {
        checker: fixture.checker,
        program: fixture.program,
      });
      expect(analysis.kind).toBe("candidate");
      if (analysis.kind !== "candidate") continue;
      expect(boundaryRegistryMatchForCandidate(analysis.candidate, resolution.registry).kind).toBe(
        "registered_boundary",
      );
    }
  });

  it.each([
    ["function parameter", 0, { parameter_name: "missing" }],
    ["object property", 1, { property_name: "missing" }],
    ["JSX prop", 2, { prop_name: "missing" }],
  ] as const)("rejects a stale %s selector", (_name, index, mutation) => {
    const { fixture, rootDir } = fixtureWithSelectors();
    const boundaries = VALID_CONFIG.boundaries.map((selector, selectorIndex) =>
      selectorIndex === index ? { ...selector, ...mutation } : selector,
    );
    const issues = runCheckForValues({ ...VALID_CONFIG, boundaries }, {}, fixture.program, rootDir);
    expect(issues.map((item) => item.message)).toEqual([expect.stringContaining("stale boundary selector:")]);
  });

  it("preserves delimiter, quote, and backslash boundaries in selector diagnostics", () => {
    const { fixture, rootDir } = fixtureWithSelectors();
    const selector = {
      ...VALID_CONFIG.boundaries[1],
      property_name: 'value|"\\',
    };
    const validation = validateClosedContractWideningConfig({ ...VALID_CONFIG, boundaries: [selector] });
    if (!validation.config) throw new Error(validation.problems.join("\n"));
    const resolution = resolveBoundaryRegistry(validation.config, fixture.program, rootDir);
    expect(resolution).toEqual({
      kind: "invalid",
      problems: ['stale boundary selector: ["object_property","sample.tsx","Input","value|\\"\\\\"]'],
    });
  });

  it.each(["./sample.tsx", ".\\sample.tsx", "nested//sample.tsx", " sample.tsx"])(
    "rejects non-canonical selector path %s",
    (sourceFile) => {
      const boundary = { ...VALID_CONFIG.boundaries[0], source_file: sourceFile };
      const validation = validateClosedContractWideningConfig({ ...VALID_CONFIG, boundaries: [boundary] });
      expect(validation.config).toBeUndefined();
      expect(validation.problems).toEqual([expect.stringContaining("canonical POSIX repository-relative path")]);
    },
  );

  it.each([
    {
      name: "function parameter overload",
      source: ["declare function accept(value: string): void;", "declare function accept(value: number): void;"].join(
        "\n",
      ),
      boundary: {
        kind: "function_parameter",
        source_file: "sample.tsx",
        declaration_name: "accept",
        parameter_name: "value",
        reason: "serialization accepts a raw role value",
      },
    },
    {
      name: "merged object property",
      source: ["interface Input { value: string }", "interface Input { value: string }"].join("\n"),
      boundary: {
        kind: "object_property",
        source_file: "sample.tsx",
        owner_type_name: "Input",
        property_name: "value",
        reason: "wire payload accepts a raw role value",
      },
    },
    {
      name: "JSX component overload",
      source: [
        "declare namespace JSX { interface Element {} }",
        "interface FirstProps { value: string }",
        "interface SecondProps { value: string }",
        "declare function Component(props: FirstProps): JSX.Element;",
        "declare function Component(props: SecondProps): JSX.Element;",
      ].join("\n"),
      boundary: {
        kind: "jsx_prop",
        source_file: "sample.tsx",
        component_name: "Component",
        prop_name: "value",
        reason: "display adapter accepts a raw role value",
      },
    },
  ] as const)("rejects an ambiguous $name selector", ({ source, boundary }) => {
    const fixture = wideningFixtureProgramFromFiles([{ path: "sample.tsx", source }], "sample.tsx");
    const rootDir = path.dirname(fixture.sourceFile.fileName);
    const validation = validateClosedContractWideningConfig({ ...VALID_CONFIG, boundaries: [boundary] });
    if (!validation.config) throw new Error(validation.problems.join("\n"));
    const resolution = resolveBoundaryRegistry(validation.config, fixture.program, rootDir);
    expect(resolution.kind).toBe("invalid");
    expect("registry" in resolution).toBe(false);
    if (resolution.kind !== "invalid") return;
    expect(resolution.problems).toEqual([expect.stringContaining("ambiguous boundary selector:")]);
    const issues = runCheckForValues({ ...VALID_CONFIG, boundaries: [boundary] }, {}, fixture.program, rootDir);
    expect(issues.map((item) => item.message)).toEqual([expect.stringContaining("ambiguous boundary selector:")]);
  });

  it.each([
    ["function parameter", 0],
    ["object property", 1],
    ["JSX prop", 2],
  ] as const)("rejects duplicate resolved $name capabilities", (_name, index) => {
    const { config, fixture, rootDir } = fixtureWithSelectors();
    const selector = config.boundaries[index];
    if (!selector) throw new Error(`missing selector at ${index}`);
    const resolution = resolveBoundaryRegistry(
      {
        ...config,
        boundaries: [selector, { ...selector, reason: "another justification for the same resolved capability" }],
      },
      fixture.program,
      rootDir,
    );
    expect(resolution.kind).toBe("invalid");
    expect("registry" in resolution).toBe(false);
    if (resolution.kind !== "invalid") return;
    expect(resolution.problems).toEqual([expect.stringContaining("duplicate resolved boundary capability:")]);
  });

  it.each([
    {
      name: "object property",
      first: {
        kind: "object_property",
        source_file: "a|b",
        owner_type_name: "C",
        property_name: "d",
        reason: "wire payload accepts the same reviewed raw role value",
      },
      second: {
        kind: "object_property",
        source_file: "a",
        owner_type_name: "b",
        property_name: "C|d",
        reason: "wire payload accepts the same reviewed raw role value",
      },
    },
    {
      name: "JSX prop",
      first: {
        kind: "jsx_prop",
        source_file: "a|b",
        component_name: "C",
        prop_name: "d",
        reason: "display adapter accepts the same reviewed raw role value",
      },
      second: {
        kind: "jsx_prop",
        source_file: "a",
        component_name: "b",
        prop_name: "C|d",
        reason: "display adapter accepts the same reviewed raw role value",
      },
    },
  ] as const)("keeps delimiter-bearing $name selector tuples distinct", ({ first, second }) => {
    const validation = validateClosedContractWideningConfig({
      ...VALID_CONFIG,
      boundaries: [first, second],
    });
    expect(validation.problems).toEqual([]);
    expect(validation.config?.boundaries).toHaveLength(2);
  });

  it("rejects a true selector duplicate when only the reason differs", () => {
    const selector = VALID_CONFIG.boundaries[1];
    const validation = validateClosedContractWideningConfig({
      ...VALID_CONFIG,
      boundaries: [selector, { ...selector, reason: "another justification for the same wire boundary" }],
    });
    expect(validation.config).toBeUndefined();
    expect(validation.problems).toEqual([expect.stringContaining("boundaries contains duplicate selectors:")]);
  });

  it("rejects malformed, broad, duplicate, and low-quality selectors", () => {
    const { fixture, rootDir } = fixtureWithSelectors();
    const broadSelector = {
      kind: "function_parameter",
      source_file: "sample.tsx",
      declaration_name: "accept",
      reason: "todo",
      allow_all_parameters: true,
    };
    const issues = runCheckForValues(
      {
        ...VALID_CONFIG,
        boundaries: [broadSelector, VALID_CONFIG.boundaries[0], VALID_CONFIG.boundaries[0]],
      },
      {},
      fixture.program,
      rootDir,
    );
    expect(issues.map((item) => item.message)).toEqual(
      expect.arrayContaining([
        expect.stringContaining('has unknown field "allow_all_parameters"'),
        expect.stringContaining('is missing field "parameter_name"'),
        expect.stringContaining("reason is too short or contains a forbidden term"),
        expect.stringContaining("boundaries contains duplicate selectors"),
      ]),
    );
  });

  it("rejects parent traversal and CCW fields in semantic-types policy", () => {
    const { fixture, rootDir } = fixtureWithSelectors();
    const traversal = {
      ...VALID_CONFIG.boundaries[0],
      source_file: "../sample.tsx",
    };
    const issues = runCheckForValues(
      { ...VALID_CONFIG, boundaries: [traversal] },
      {
        closed_contract_boundaries: [],
        diagnostic_codes: { CCW000: "wrong owner" },
      },
      fixture.program,
      rootDir,
    );
    expect(issues.map((item) => item.message)).toEqual(
      expect.arrayContaining([
        expect.stringContaining("repository-relative path without parent traversal"),
        "semantic-types policy must not own closed_contract_boundaries",
        "semantic-types policy must not own CCW diagnostic codes",
      ]),
    );
  });

  it("keeps checkFrontendUsage independent from a missing CCW config", () => {
    const root = setupTestRoot();
    try {
      fs.writeFileSync(path.join(root, "frontend/src/sample.ts"), 'const value: string = "ok";\n');
      expect(fs.existsSync(path.join(root, "config/policy/closed-contract-widening.json"))).toBe(false);
      expect(checkFrontendUsage(root)).toEqual([]);
    } finally {
      teardownTestRoot(root);
    }
  });
});
