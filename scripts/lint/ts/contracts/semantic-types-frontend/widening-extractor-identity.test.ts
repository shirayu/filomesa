import path from "node:path";
import ts from "@typescript/typescript6";
import { afterEach, describe, expect, it } from "vitest";
import {
  boundaryRegistryMatchForCandidate,
  type DestinationEvidence,
  destinationEvidenceForExpression,
  expressionWideningAnalysisForExpression,
} from "./widening";
import type { ClosedContractWideningConfig } from "./widening-boundary-config";
import { resolveBoundaryRegistry } from "./widening-boundary-registry";
import { jsxPrelude } from "./widening-extractor-oracle-builders.test-support";
import {
  cleanupWideningFixtureTempDirs,
  expressionByText,
  type WideningFixtureFile,
  wideningFixtureProgramFromFiles,
} from "./widening-harness";

afterEach(cleanupWideningFixtureTempDirs);

type ExactDestination = "call_argument" | "object_property" | "jsx_prop";
type DeclarationOrigin = "entry" | "imported";

interface IdentityCase {
  readonly destination: ExactDestination;
  readonly origin: DeclarationOrigin;
}

const IDENTITY_CASES: readonly IdentityCase[] = [
  { destination: "call_argument", origin: "entry" },
  { destination: "call_argument", origin: "imported" },
  { destination: "object_property", origin: "entry" },
  { destination: "object_property", origin: "imported" },
  { destination: "jsx_prop", origin: "entry" },
  { destination: "jsx_prop", origin: "imported" },
];

const callFiles = (origin: DeclarationOrigin): readonly WideningFixtureFile[] => {
  const declarations = `
    declare function Sibling(value: string): void;
    declare function Target(value: string): void;
  `;
  if (origin === "entry") {
    return [{ path: "sample.tsx", source: `${declarations} declare const selected: string; Target(selected);` }];
  }
  return [
    { path: "contracts.ts", source: declarations.replaceAll("declare function", "export declare function") },
    {
      path: "sample.tsx",
      source: `import { Target } from "./contracts.js"; declare const selected: string; Target(selected);`,
    },
  ];
};

const objectFiles = (origin: DeclarationOrigin): readonly WideningFixtureFile[] => {
  const contracts = `
    interface SiblingOptions { role: string; }
    interface TargetOptions { role: string; }
  `;
  const usage = `
    declare const selected: string;
    declare function Sibling(options: SiblingOptions): void;
    declare function Target(options: TargetOptions): void;
    Target({ role: selected });
  `;
  if (origin === "entry") return [{ path: "sample.tsx", source: `${contracts}${usage}` }];
  return [
    { path: "contracts.ts", source: contracts.replaceAll("interface", "export interface") },
    {
      path: "sample.tsx",
      source: `import type { SiblingOptions, TargetOptions } from "./contracts.js"; ${usage}`,
    },
  ];
};

const jsxFiles = (origin: DeclarationOrigin): readonly WideningFixtureFile[] => {
  const contracts = `
    interface SiblingProps { value: string; }
    interface TargetProps { value: string; }
  `;
  const usage = `
    ${jsxPrelude}
    declare const selected: string;
    declare function Sibling(props: SiblingProps): any;
    declare function Target(props: TargetProps): any;
    <Target value={selected} />;
  `;
  if (origin === "entry") return [{ path: "sample.tsx", source: `${contracts}${usage}` }];
  return [
    { path: "contracts.ts", source: contracts.replaceAll("interface", "export interface") },
    {
      path: "sample.tsx",
      source: `import type { SiblingProps, TargetProps } from "./contracts.js"; ${usage}`,
    },
  ];
};

const filesForCase = ({ destination, origin }: IdentityCase): readonly WideningFixtureFile[] => {
  if (destination === "call_argument") return callFiles(origin);
  if (destination === "object_property") return objectFiles(origin);
  return jsxFiles(origin);
};

const sourceFileByName = (program: ts.Program, fileName: string): ts.SourceFile => {
  const sourceFile = program.getSourceFiles().find((candidate) => path.basename(candidate.fileName) === fileName);
  if (!sourceFile) throw new Error(`missing fixture source file ${fileName}`);
  return sourceFile;
};

const functionByName = (sourceFile: ts.SourceFile, name: string): ts.FunctionDeclaration => {
  const declaration = sourceFile.statements.find(
    (statement): statement is ts.FunctionDeclaration =>
      ts.isFunctionDeclaration(statement) && statement.name?.text === name,
  );
  if (!declaration) throw new Error(`missing function declaration ${name}`);
  return declaration;
};

const propertyByInterfaceName = (sourceFile: ts.SourceFile, interfaceName: string): ts.PropertySignature => {
  const owner = sourceFile.statements.find(
    (statement): statement is ts.InterfaceDeclaration =>
      ts.isInterfaceDeclaration(statement) && statement.name.text === interfaceName,
  );
  const property = owner?.members.find(ts.isPropertySignature);
  if (!property) throw new Error(`missing property declaration on ${interfaceName}`);
  return property;
};

const assertCallIdentity = (evidence: DestinationEvidence, declarationSource: ts.SourceFile): void => {
  expect(evidence.source).toBe("call_argument");
  if (evidence.source !== "call_argument") return;
  expect(evidence.parameterSlot.kind).toBe("exact_parameter_slot");
  if (evidence.parameterSlot.kind !== "exact_parameter_slot") return;
  const target = functionByName(declarationSource, "Target").parameters[0];
  const sibling = functionByName(declarationSource, "Sibling").parameters[0];
  expect(target.getText()).toBe(sibling.getText());
  expect(evidence.parameterSlot.parameterDeclaration).toBe(target);
  expect(evidence.parameterSlot.parameterDeclaration).not.toBe(sibling);
};

const assertObjectIdentity = (
  evidence: DestinationEvidence,
  entrySource: ts.SourceFile,
  declarationSource: ts.SourceFile,
): void => {
  expect(evidence.source).toBe("object_property");
  if (evidence.source !== "object_property") return;
  expect(evidence.propertySlot.kind).toBe("exact_object_property_slot");
  if (evidence.propertySlot.kind !== "exact_object_property_slot") return;
  const targetOwner = functionByName(entrySource, "Target");
  const siblingOwner = functionByName(entrySource, "Sibling");
  const targetLeaf = propertyByInterfaceName(declarationSource, "TargetOptions");
  const siblingLeaf = propertyByInterfaceName(declarationSource, "SiblingOptions");
  expect(targetLeaf.getText()).toBe(siblingLeaf.getText());
  expect(evidence.parameterDeclaration).toBe(targetOwner.parameters[0]);
  expect(evidence.parameterDeclaration).not.toBe(siblingOwner.parameters[0]);
  expect(evidence.ownerEvidence?.declaration).toBe(targetOwner.parameters[0]);
  expect(evidence.propertySlot.propertyDeclaration).toBe(targetLeaf);
  expect(evidence.propertySlot.propertyDeclaration).not.toBe(siblingLeaf);
  expect(evidence.leafEvidence?.declaration).toBe(targetLeaf);
  expect(evidence.calleeDeclaration).toBe(targetOwner);
};

const assertJsxIdentity = (
  evidence: DestinationEvidence,
  entrySource: ts.SourceFile,
  declarationSource: ts.SourceFile,
): void => {
  expect(evidence.source).toBe("jsx_prop");
  if (evidence.source !== "jsx_prop") return;
  expect(evidence.propSlot.kind).toBe("exact_jsx_prop_slot");
  if (evidence.propSlot.kind !== "exact_jsx_prop_slot") return;
  const targetComponent = functionByName(entrySource, "Target");
  const siblingComponent = functionByName(entrySource, "Sibling");
  const targetProp = propertyByInterfaceName(declarationSource, "TargetProps");
  const siblingProp = propertyByInterfaceName(declarationSource, "SiblingProps");
  expect(targetProp.getText()).toBe(siblingProp.getText());
  expect(evidence.propSlot.propDeclaration).toBe(targetProp);
  expect(evidence.propSlot.propDeclaration).not.toBe(siblingProp);
  expect(evidence.propSlot.componentDeclaration).toBe(targetComponent);
  expect(evidence.propSlot.componentDeclaration).not.toBe(siblingComponent);
};

describe("DestinationEvidence exact declaration identity", () => {
  it.each(IDENTITY_CASES)("selects the intended $origin $destination declarations", (identityCase) => {
    const { checker, program, sourceFile } = wideningFixtureProgramFromFiles(filesForCase(identityCase), "sample.tsx");
    const expression = expressionByText(sourceFile, "selected");
    const evidence = destinationEvidenceForExpression(expression, { checker, program });
    expect(evidence).toBeDefined();
    if (!evidence) return;
    const declarationSource = sourceFileByName(
      program,
      identityCase.origin === "entry" ? "sample.tsx" : "contracts.ts",
    );
    if (identityCase.destination === "call_argument") assertCallIdentity(evidence, declarationSource);
    if (identityCase.destination === "object_property") {
      assertObjectIdentity(evidence, sourceFile, declarationSource);
    }
    if (identityCase.destination === "jsx_prop") assertJsxIdentity(evidence, sourceFile, declarationSource);
  });
});

describe("JSX tag alias unwrap for imported components", () => {
  const importedComponentFiles: readonly WideningFixtureFile[] = [
    {
      path: "widget.ts",
      source: `
        export interface WidgetProps { value: string; }
        export declare function Widget(props: WidgetProps): any;
      `,
    },
    {
      path: "sample.tsx",
      source: `
        ${jsxPrelude}
        import { Widget } from "./widget.js";
        declare const selected: string;
        <Widget value={selected} />;
      `,
    },
  ];

  it("resolves componentDeclaration to the real declaration, not the import specifier", () => {
    const { checker, program, sourceFile } = wideningFixtureProgramFromFiles(importedComponentFiles, "sample.tsx");
    const expression = expressionByText(sourceFile, "selected");
    const evidence = destinationEvidenceForExpression(expression, { checker, program });
    expect(evidence).toBeDefined();
    if (!evidence) return;
    expect(evidence.source).toBe("jsx_prop");
    if (evidence.source !== "jsx_prop") return;
    expect(evidence.propSlot.kind).toBe("exact_jsx_prop_slot");
    if (evidence.propSlot.kind !== "exact_jsx_prop_slot") return;
    const widgetSource = sourceFileByName(program, "widget.ts");
    const widgetDeclaration = functionByName(widgetSource, "Widget");
    expect(evidence.propSlot.componentDeclaration).toBe(widgetDeclaration);
    expect(ts.isImportSpecifier(evidence.propSlot.componentDeclaration)).toBe(false);
  });

  it("matches a boundary selector built from the real declaration and suppresses only that capability", () => {
    const { checker, program, sourceFile } = wideningFixtureProgramFromFiles(importedComponentFiles, "sample.tsx");
    const expression = expressionByText(sourceFile, "selected");
    const analysis = expressionWideningAnalysisForExpression(expression, { checker, program });
    expect(analysis.kind).toBe("candidate");
    if (analysis.kind !== "candidate") return;

    const widgetSource = sourceFileByName(program, "widget.ts");
    const config: ClosedContractWideningConfig = {
      schema_version: 1,
      diagnostic_codes: { CCW000: "closed contract widened to a raw primitive target" },
      boundaries: [
        {
          kind: "jsx_prop",
          source_file: "widget.ts",
          component_name: "Widget",
          prop_name: "value",
          reason: "Reviewed fixture boundary",
        },
      ],
      exemption_reasons: { minimum_length: 12, forbidden_terms: ["todo", "temporary"] },
    };
    const resolution = resolveBoundaryRegistry(config, program, path.dirname(widgetSource.fileName));
    expect(resolution.kind).toBe("valid");
    if (resolution.kind !== "valid") return;
    expect(resolution.registry.selectors).toHaveLength(1);
    const selector = resolution.registry.selectors[0];
    if (!selector) throw new Error("missing resolved Widget boundary selector");
    expect(selector.kind).toBe("jsx_prop");
    if (selector.kind !== "jsx_prop") return;

    expect(boundaryRegistryMatchForCandidate(analysis.candidate, resolution.registry)).toEqual({
      kind: "registered_boundary",
      selector,
    });

    const importSpecifier = sourceFile.statements
      .flatMap((statement) => (ts.isImportDeclaration(statement) ? [statement] : []))
      .flatMap((importDeclaration) => {
        const namedBindings = importDeclaration.importClause?.namedBindings;
        return namedBindings && ts.isNamedImports(namedBindings) ? namedBindings.elements : [];
      })[0];
    if (!importSpecifier) throw new Error("missing import specifier for Widget");
    const staleSelector = {
      ...selector,
      componentDeclaration: importSpecifier,
    };
    expect(boundaryRegistryMatchForCandidate(analysis.candidate, { selectors: [staleSelector] })).toEqual({
      kind: "not_registered_boundary",
      reason: "selector_not_registered",
    });
  });
});
