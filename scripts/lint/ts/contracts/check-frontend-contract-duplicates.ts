import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";
import {
  API_ROUTE_LITERAL_PATTERN,
  CONTRACT_DEFAULT_TARGETS,
  GENERATED_NUMERIC_CONSTANT_TARGETS,
  GENERATED_STRING_CONSTANT_TARGETS,
  GENERIC_PROVIDER_DEFAULT_FIELDS,
  GENERIC_WORKFLOW_EVENT_DEFAULT_FIELDS,
  MODEL_SELECTOR_DEFAULT_FIELDS,
  PROVIDER_CONTEXT_FIELD_NAMES,
  WORKFLOW_EVENT_CONTEXT_FIELD_NAMES,
  WORKFLOW_EVENT_RECEIVER_NAMES,
} from "./frontend-contract-duplicate-targets";
import {
  type GeneratedContractIndex,
  type GeneratedContractValueSet,
  readGeneratedContractIndex,
} from "./generated-contract-index";

const shouldSkip = (filePath: string): boolean => {
  const normalized = filePath.replaceAll("\\", "/");
  return (
    normalized.endsWith(".gen.ts") ||
    normalized.endsWith(".test.ts") ||
    normalized.endsWith(".test.tsx") ||
    normalized.includes("/__tests__/")
  );
};

const stringValues = (node: ts.Node): Set<string> => {
  const values = new Set<string>();
  const visit = (child: ts.Node) => {
    if (ts.isStringLiteral(child)) values.add(child.text);
    ts.forEachChild(child, visit);
  };
  visit(node);
  return values;
};

const sameStringSet = (actual: ReadonlySet<string>, expected: ReadonlySet<string>): boolean =>
  expected.size === actual.size && [...expected].every((value) => actual.has(value));

const duplicateGeneratedValueSet = (
  node: ts.Node,
  generatedContracts: GeneratedContractIndex,
): GeneratedContractValueSet | null => {
  const values = stringValues(node);
  if (values.size <= 1) return null;
  return generatedContracts.valueSets.find((valueSet) => sameStringSet(values, valueSet.values)) ?? null;
};

const duplicatesGeneratedValueSet = (node: ts.Node, generatedContracts: GeneratedContractIndex) => {
  if (
    ts.isUnionTypeNode(node) ||
    isRuntimeClosedValueCollection(node) ||
    (ts.isBinaryExpression(node) && node.operatorToken.kind === ts.SyntaxKind.BarBarToken)
  ) {
    return duplicateGeneratedValueSet(node, generatedContracts);
  }
  return null;
};

const lineHasReasonedAnnotation = (source: ts.SourceFile, line: number, marker: string): boolean => {
  const text = sourceLineText(source, line);
  const markerIndex = text.indexOf(marker);
  return markerIndex !== -1 && text.slice(markerIndex + marker.length).trim().length > 0;
};

const isRuntimeClosedValueCollection = (node: ts.Node): boolean =>
  ts.isArrayLiteralExpression(node) ||
  (ts.isNewExpression(node) && ts.isIdentifier(node.expression) && node.expression.text === "Set");

const isLiteralDefaultValue = (node: ts.Expression): boolean =>
  ts.isStringLiteral(node) ||
  ts.isNumericLiteral(node) ||
  ts.isNoSubstitutionTemplateLiteral(node) ||
  node.kind === ts.SyntaxKind.TrueKeyword ||
  node.kind === ts.SyntaxKind.FalseKeyword ||
  node.kind === ts.SyntaxKind.NullKeyword;

const isStaticDefaultValue = (node: ts.Expression): boolean => {
  if (isLiteralDefaultValue(node)) return true;
  if (ts.isArrayLiteralExpression(node)) {
    return node.elements.every((element) => ts.isExpression(element) && isStaticDefaultValue(element));
  }
  if (ts.isObjectLiteralExpression(node)) {
    return node.properties.every((property) => {
      return ts.isPropertyAssignment(property) && isStaticDefaultValue(property.initializer);
    });
  }
  return false;
};

const propertyNameText = (name: ts.PropertyName): string | null => {
  if (ts.isIdentifier(name) || ts.isStringLiteral(name) || ts.isNumericLiteral(name)) return name.text;
  return null;
};

const nullishLeftPropertyName = (node: ts.Expression): string | null => {
  if (ts.isPropertyAccessExpression(node)) return node.name.text;
  if (ts.isElementAccessExpression(node) && ts.isStringLiteral(node.argumentExpression))
    return node.argumentExpression.text;
  if (ts.isIdentifier(node)) return node.text;
  return null;
};

const isProviderReceiver = (node: ts.Expression): boolean =>
  ts.isPropertyAccessExpression(node) && ts.isIdentifier(node.expression) && node.expression.text === "provider";

const hasSiblingPropertyName = (node: ts.PropertyAssignment, names: ReadonlySet<string>): boolean => {
  if (!ts.isObjectLiteralExpression(node.parent)) return false;
  return node.parent.properties.some((property) => {
    if (!ts.isPropertyAssignment(property)) return false;
    const name = propertyNameText(property.name);
    return name !== null && names.has(name);
  });
};

const isWorkflowEventReceiver = (node: ts.Expression): boolean =>
  ts.isPropertyAccessExpression(node) &&
  ts.isIdentifier(node.expression) &&
  WORKFLOW_EVENT_RECEIVER_NAMES.has(node.expression.text);

const defaultTargetForNullishExpression = (node: ts.BinaryExpression): string | null => {
  if (node.operatorToken.kind !== ts.SyntaxKind.QuestionQuestionToken) return null;
  const propertyName = nullishLeftPropertyName(node.left);
  if (propertyName === null) return null;
  if (MODEL_SELECTOR_DEFAULT_FIELDS.has(propertyName)) {
    if (!isStaticDefaultValue(node.right)) return null;
    return CONTRACT_DEFAULT_TARGETS.get(propertyName) ?? null;
  }
  if (!isLiteralDefaultValue(node.right)) return null;
  if (GENERIC_PROVIDER_DEFAULT_FIELDS.has(propertyName) && !isProviderReceiver(node.left)) return null;
  if (GENERIC_WORKFLOW_EVENT_DEFAULT_FIELDS.has(propertyName) && !isWorkflowEventReceiver(node.left)) return null;
  return CONTRACT_DEFAULT_TARGETS.get(propertyName) ?? null;
};

const defaultTargetForPropertyAssignment = (node: ts.PropertyAssignment): string | null => {
  const propertyName = propertyNameText(node.name);
  if (propertyName === null) return null;
  if (MODEL_SELECTOR_DEFAULT_FIELDS.has(propertyName)) {
    if (!isStaticDefaultValue(node.initializer)) return null;
    if (!hasSiblingPropertyName(node, MODEL_SELECTOR_DEFAULT_FIELDS)) return null;
    return CONTRACT_DEFAULT_TARGETS.get(propertyName) ?? null;
  }
  if (!isLiteralDefaultValue(node.initializer)) return null;
  if (
    GENERIC_PROVIDER_DEFAULT_FIELDS.has(propertyName) &&
    !hasSiblingPropertyName(node, PROVIDER_CONTEXT_FIELD_NAMES)
  ) {
    return null;
  }
  if (
    GENERIC_WORKFLOW_EVENT_DEFAULT_FIELDS.has(propertyName) &&
    !hasSiblingPropertyName(node, WORKFLOW_EVENT_CONTEXT_FIELD_NAMES)
  ) {
    return null;
  }
  return CONTRACT_DEFAULT_TARGETS.get(propertyName) ?? null;
};

const defaultTargetForNode = (node: ts.Node): string | null => {
  if (ts.isBinaryExpression(node)) return defaultTargetForNullishExpression(node);
  if (ts.isPropertyAssignment(node)) return defaultTargetForPropertyAssignment(node);
  return null;
};

const generatedStringTargetForNode = (node: ts.Node): { value: string; target: string } | null => {
  if (!ts.isStringLiteral(node) && !ts.isNoSubstitutionTemplateLiteral(node)) return null;
  const target = GENERATED_STRING_CONSTANT_TARGETS.get(node.text);
  if (target) return { value: node.text, target };
  if (API_ROUTE_LITERAL_PATTERN.test(node.text)) return { value: node.text, target: "generated SDK route constants" };
  return null;
};

const isNumericLiteralValue = (node: ts.Node, value: number): boolean =>
  ts.isNumericLiteral(node) && Number(node.text) === value;

const generatedNumericTargetForNode = (node: ts.Node): { value: number; target: string } | null => {
  for (const [value, target] of GENERATED_NUMERIC_CONSTANT_TARGETS) {
    if (!isNumericLiteralValue(node, value)) continue;
    const parent = node.parent;
    const propertyName =
      parent && ts.isPropertyAssignment(parent)
        ? propertyNameText(parent.name)
        : ts.isVariableDeclaration(parent)
          ? parent.name.getText()
          : null;
    if (propertyName?.toLowerCase().includes("pending") || propertyName?.toLowerCase().includes("delete")) {
      return { value, target };
    }
  }
  return null;
};

const propertyContextName = (node: ts.Node): string | null => {
  const parent = node.parent;
  if (parent && ts.isPropertyAssignment(parent) && parent.initializer === node) {
    return propertyNameText(parent.name);
  }
  if (parent && ts.isBinaryExpression(parent)) {
    const other = parent.left === node ? parent.right : parent.left;
    if (ts.isPropertyAccessExpression(other)) return other.name.text;
    if (ts.isElementAccessExpression(other) && ts.isStringLiteral(other.argumentExpression)) {
      return other.argumentExpression.text;
    }
  }
  return null;
};

const generatedWorkflowTargetForNode = (
  node: ts.Node,
  generatedContracts: GeneratedContractIndex,
): { value: string; target: string } | null => {
  if (!ts.isStringLiteral(node) && !ts.isNoSubstitutionTemplateLiteral(node)) return null;
  const contextName = propertyContextName(node);
  const objectName =
    contextName === "interaction_kind"
      ? "INTERACTION_KIND"
      : contextName === "component"
        ? "INTERACTION_COMPONENT"
        : contextName === "event_kind"
          ? "WORKFLOW_UI_ACTION_EVENT_KIND"
          : null;
  if (objectName === null) return null;
  const valueSet = generatedContracts.valuesByObjectName.get(objectName);
  const target = valueSet?.targetsByValue.get(node.text);
  if (target) return { value: node.text, target };
  return null;
};

const isGeneratedTypeModule = (modulePath: string): boolean =>
  modulePath === "@/types/api" ||
  modulePath === "@/types/workflow" ||
  modulePath.endsWith("/types/api/types.gen") ||
  modulePath.endsWith("/types/workflow/types.gen") ||
  modulePath === "@/types/api/types.gen" ||
  modulePath === "@/types/workflow/types.gen";

const importedClosedContractTypeNames = (
  node: ts.ImportDeclaration,
  generatedContracts: GeneratedContractIndex,
): readonly { specifier: ts.ImportSpecifier; typeName: string }[] => {
  if (!ts.isStringLiteral(node.moduleSpecifier) || !isGeneratedTypeModule(node.moduleSpecifier.text)) return [];
  const namedBindings = node.importClause?.namedBindings;
  if (!namedBindings || !ts.isNamedImports(namedBindings)) return [];
  return namedBindings.elements
    .map((specifier) => ({
      specifier,
      typeName: specifier.propertyName?.text ?? specifier.name.text,
    }))
    .filter(({ typeName }) => generatedContracts.closedTypeNames.has(typeName));
};

type DuplicateNodeTarget =
  | { kind: "valueSet"; valueSet: GeneratedContractValueSet }
  | { kind: "default"; target: string }
  | { kind: "constant"; value: string | number; target: string };

const duplicateTargetForNode = (
  node: ts.Node,
  generatedContracts: GeneratedContractIndex,
): DuplicateNodeTarget | null => {
  const generatedValueSet = duplicatesGeneratedValueSet(node, generatedContracts);
  if (generatedValueSet) return { kind: "valueSet", valueSet: generatedValueSet };

  const defaultTarget = defaultTargetForNode(node);
  if (defaultTarget !== null) return { kind: "default", target: defaultTarget };

  const stringTarget = generatedStringTargetForNode(node);
  if (stringTarget !== null) return { kind: "constant", value: stringTarget.value, target: stringTarget.target };

  const numericTarget = generatedNumericTargetForNode(node);
  if (numericTarget !== null) return { kind: "constant", value: numericTarget.value, target: numericTarget.target };

  const workflowTarget = generatedWorkflowTargetForNode(node, generatedContracts);
  if (workflowTarget !== null) return { kind: "constant", value: workflowTarget.value, target: workflowTarget.target };

  return null;
};

const sourceLineText = (source: ts.SourceFile, line: number): string => {
  const lineStarts = source.getLineStarts();
  const lineStart = lineStarts[line] ?? 0;
  const nextLineStart = lineStarts[line + 1] ?? source.text.length;
  return source.text.slice(lineStart, nextLineStart);
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  const issues: Issue[] = [];
  const sourceRoot = path.join(rootDir, "frontend", "src");
  const generatedContracts = readGeneratedContractIndex(rootDir);

  for (const filePath of collectRepositoryFiles([sourceRoot], { extensions: [".ts", ".tsx"] })) {
    if (shouldSkip(filePath)) continue;
    const source = ts.createSourceFile(filePath, fs.readFileSync(filePath, "utf8"), ts.ScriptTarget.Latest, true);
    const location = (node: ts.Node) => source.getLineAndCharacterOfPosition(node.getStart(source));
    const reportGeneratedValueSetDuplicate = (node: ts.Node, valueSet: GeneratedContractValueSet) => {
      const { line, character } = source.getLineAndCharacterOfPosition(node.getStart(source));
      if (lineHasReasonedAnnotation(source, line, "contract-duplicate-ok:")) return;
      issues.push({
        file: path.relative(rootDir, filePath),
        line: line + 1,
        column: character + 1,
        message: `${valueSet.typeName} values are duplicated; import ${valueSet.typeName}/${valueSet.objectName} from generated contracts.`,
      });
    };
    const reportDefaultDuplicate = (node: ts.Node, target: string) => {
      const { line, character } = location(node);
      if (lineHasReasonedAnnotation(source, line, "contract-default-ok:")) return;
      issues.push({
        file: path.relative(rootDir, filePath),
        line: line + 1,
        column: character + 1,
        message: `Contract default literal is duplicated; import ${target} from generated contracts.`,
      });
    };
    const reportGeneratedConstantDuplicate = (node: ts.Node, value: string | number, target: string) => {
      const { line, character } = location(node);
      if (lineHasReasonedAnnotation(source, line, "contract-duplicate-ok:")) return;
      issues.push({
        file: path.relative(rootDir, filePath),
        line: line + 1,
        column: character + 1,
        message: `Generated contract value ${JSON.stringify(value)} is duplicated; import ${target} from generated contracts.`,
      });
    };
    const reportForbiddenClosedTypeImport = (node: ts.ImportSpecifier, typeName: string) => {
      const { line, character } = location(node);
      if (lineHasReasonedAnnotation(source, line, "contract-type-import-ok:")) return;
      issues.push({
        file: path.relative(rootDir, filePath),
        line: line + 1,
        column: character + 1,
        message: `${typeName} is a closed string contract type; import it from generated contracts instead of types.gen.`,
      });
    };
    const reportImportDeclaration = (node: ts.ImportDeclaration): boolean => {
      const imports = importedClosedContractTypeNames(node, generatedContracts);
      for (const { specifier, typeName } of imports) reportForbiddenClosedTypeImport(specifier, typeName);
      return imports.length > 0;
    };
    const reportContractDuplicateTarget = (node: ts.Node, duplicateTarget: DuplicateNodeTarget): void => {
      if (duplicateTarget.kind === "valueSet") {
        reportGeneratedValueSetDuplicate(node, duplicateTarget.valueSet);
      } else if (duplicateTarget.kind === "default") {
        reportDefaultDuplicate(node, duplicateTarget.target);
      } else {
        reportGeneratedConstantDuplicate(node, duplicateTarget.value, duplicateTarget.target);
      }
    };

    const reportDuplicateNode = (node: ts.Node): boolean => {
      if (ts.isImportDeclaration(node)) {
        return reportImportDeclaration(node);
      }
      const duplicateTarget = duplicateTargetForNode(node, generatedContracts);
      if (duplicateTarget === null) return false;
      reportContractDuplicateTarget(node, duplicateTarget);
      return true;
    };

    const visit = (node: ts.Node) => {
      if (reportDuplicateNode(node)) {
        return;
      }
      ts.forEachChild(node, visit);
    };
    ts.forEachChild(source, visit);
  }

  return issues;
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "No duplicated frontend contract value sets detected.");
}
