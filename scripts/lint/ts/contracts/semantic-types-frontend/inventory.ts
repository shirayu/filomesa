import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../../lib/lint-runner";
import {
  bindingNames,
  classify,
  isCandidateName,
  matchesExcludedName,
  type Policy,
  shouldScan,
  validExemptionReason,
} from "./candidates";
import { loadSemanticTypesPolicy } from "./policy-guard";
import { exemptionFor, normalize, POLICY_PATH } from "./shared";

export interface FrontendExemptionInventoryItem {
  classification: string;
  declarationKind: string;
  file: string;
  language: "typescript";
  line: number;
  module: string;
  name: string;
  reason: string;
  reasonValid: boolean;
  resolvedType: string;
}

export interface FrontendExemptionSummary {
  byReason: Record<string, number>;
  total: number;
}

export const summarizeFrontendExemptions = (items: FrontendExemptionInventoryItem[]): FrontendExemptionSummary => {
  const byReason: Record<string, number> = {};
  for (const item of items) {
    byReason[item.reason] = (byReason[item.reason] ?? 0) + 1;
  }
  return { byReason, total: items.length };
};

export interface FrontendExternalCandidateInventoryItem {
  declarationKind: string;
  file: string;
  language: "typescript";
  line: number;
  matchedExcludedMatcher: string;
  module: string;
  name: string;
  resolvedType: string;
}

export interface FrontendExternalCandidateSummary {
  byMatcher: Record<string, number>;
  total: number;
}

export const summarizeFrontendExternalCandidates = (
  items: FrontendExternalCandidateInventoryItem[],
): FrontendExternalCandidateSummary => {
  const byMatcher: Record<string, number> = {};
  for (const item of items) {
    byMatcher[item.matchedExcludedMatcher] = (byMatcher[item.matchedExcludedMatcher] ?? 0) + 1;
  }
  return { byMatcher, total: items.length };
};

export const checkFrontendExemptionBudget = (policy: Policy, items: FrontendExemptionInventoryItem[]): Issue[] => {
  const budget = policy.frontend_exemption_budget;
  if (!budget) return [];

  const summary = summarizeFrontendExemptions(items);
  const issues: Issue[] = [];
  if (summary.total > budget.max_total) {
    issues.push({
      file: POLICY_PATH,
      line: 1,
      column: 1,
      message: `SEMTYP007: frontend semantic exemption total ${summary.total} exceeds budget ${budget.max_total}`,
    });
  }

  for (const [reason, count] of Object.entries(summary.byReason)) {
    const max = budget.by_reason[reason] ?? 0;
    if (count > max) {
      issues.push({
        file: POLICY_PATH,
        line: 1,
        column: 1,
        message: `SEMTYP007: frontend semantic exemption reason "${reason}" has ${count}, budget ${max}`,
      });
    }
  }
  return issues;
};

const declarationKind = (node: ts.Node): string => {
  if (ts.isParameter(node)) return "parameter";
  if (ts.isPropertyDeclaration(node) || ts.isPropertySignature(node) || ts.isPropertyAssignment(node))
    return "property";
  return "variable";
};

const inventoryItemsForDeclaration = (
  sourceFile: ts.SourceFile,
  checker: ts.TypeChecker,
  policy: Policy,
  relative: string,
  node:
    | ts.VariableDeclaration
    | ts.ParameterDeclaration
    | ts.PropertyDeclaration
    | ts.PropertySignature
    | ts.PropertyAssignment,
): FrontendExemptionInventoryItem[] => {
  const exemption = exemptionFor(sourceFile, node);
  if (!exemption?.validPosition) return [];
  return bindingNames(node.name)
    .filter((identifier) => isCandidateName(identifier.text, policy))
    .map((identifier) => ({
      classification: classify(identifier.text, policy),
      declarationKind: declarationKind(node),
      file: relative,
      language: "typescript",
      line: sourceFile.getLineAndCharacterOfPosition(exemption.start).line + 1,
      module: normalize(path.dirname(relative)),
      name: identifier.text,
      reason: exemption.reason,
      reasonValid: validExemptionReason(exemption.reason, policy),
      resolvedType: checker.typeToString(checker.getTypeAtLocation(identifier)),
    }));
};

const loadFrontendProgram = (rootDir: string): { program: ts.Program; checker: ts.TypeChecker; policy: Policy } => {
  const configPath = ts.findConfigFile(rootDir, ts.sys.fileExists, "tsconfig.json");
  if (!configPath) throw new Error("tsconfig.json was not found");
  const config = ts.readConfigFile(configPath, ts.sys.readFile);
  const parsed = ts.parseJsonConfigFileContent(config.config, ts.sys, rootDir);
  const program = ts.createProgram(parsed.fileNames, parsed.options);
  const checker = program.getTypeChecker();
  const policy = loadSemanticTypesPolicy(rootDir);
  return { program, checker, policy };
};

export const collectFrontendExemptionInventory = (
  rootDir: string = process.cwd(),
): FrontendExemptionInventoryItem[] => {
  const { program, checker, policy } = loadFrontendProgram(rootDir);
  return collectFrontendExemptionInventoryFromProgram(rootDir, program, checker, policy);
};

export const collectFrontendExemptionInventoryFromProgram = (
  rootDir: string,
  program: ts.Program,
  checker: ts.TypeChecker,
  policy: Policy,
): FrontendExemptionInventoryItem[] => {
  const items: FrontendExemptionInventoryItem[] = [];

  for (const sourceFile of program.getSourceFiles()) {
    if (!shouldScan(sourceFile.fileName, rootDir)) continue;
    const relative = normalize(path.relative(rootDir, sourceFile.fileName));
    const visit = (node: ts.Node): void => {
      if (
        ts.isVariableDeclaration(node) ||
        ts.isParameter(node) ||
        ts.isPropertyDeclaration(node) ||
        ts.isPropertySignature(node) ||
        ts.isPropertyAssignment(node)
      ) {
        items.push(...inventoryItemsForDeclaration(sourceFile, checker, policy, relative, node));
      }
      ts.forEachChild(node, visit);
    };
    visit(sourceFile);
  }
  return items.sort((left, right) =>
    `${left.file}:${left.line}:${left.name}`.localeCompare(`${right.file}:${right.line}:${right.name}`),
  );
};

const externalCandidateItemForDeclaration = (
  sourceFile: ts.SourceFile,
  checker: ts.TypeChecker,
  policy: Policy,
  relative: string,
  node:
    | ts.VariableDeclaration
    | ts.ParameterDeclaration
    | ts.PropertyDeclaration
    | ts.PropertySignature
    | ts.PropertyAssignment,
): FrontendExternalCandidateInventoryItem[] =>
  bindingNames(node.name)
    .filter(
      (identifier) =>
        isCandidateName(identifier.text, policy) &&
        classify(identifier.text, policy) === "external" &&
        checker.getTypeAtLocation(identifier).getCallSignatures().length === 0,
    )
    .map((identifier) => {
      const matcher = policy.excluded_name_matchers.find((candidate) =>
        matchesExcludedName(candidate, identifier.text),
      );
      const matchedExcludedMatcher = matcher ? `${matcher.kind}:${matcher.value}` : "";
      return {
        declarationKind: declarationKind(node),
        file: relative,
        language: "typescript" as const,
        line: sourceFile.getLineAndCharacterOfPosition(node.getStart(sourceFile)).line + 1,
        matchedExcludedMatcher,
        module: normalize(path.dirname(relative)),
        name: identifier.text,
        resolvedType: checker.typeToString(checker.getTypeAtLocation(identifier)),
      };
    });

export const collectFrontendExternalCandidateInventory = (
  rootDir: string = process.cwd(),
): FrontendExternalCandidateInventoryItem[] => {
  const { program, checker, policy } = loadFrontendProgram(rootDir);
  return collectFrontendExternalCandidateInventoryFromProgram(rootDir, program, checker, policy);
};

export const collectFrontendExternalCandidateInventoryFromProgram = (
  rootDir: string,
  program: ts.Program,
  checker: ts.TypeChecker,
  policy: Policy,
): FrontendExternalCandidateInventoryItem[] => {
  const items: FrontendExternalCandidateInventoryItem[] = [];

  for (const sourceFile of program.getSourceFiles()) {
    if (!shouldScan(sourceFile.fileName, rootDir)) continue;
    const relative = normalize(path.relative(rootDir, sourceFile.fileName));
    const visit = (node: ts.Node): void => {
      if (
        ts.isVariableDeclaration(node) ||
        ts.isParameter(node) ||
        ts.isPropertyDeclaration(node) ||
        ts.isPropertySignature(node) ||
        ts.isPropertyAssignment(node)
      ) {
        items.push(...externalCandidateItemForDeclaration(sourceFile, checker, policy, relative, node));
      }
      ts.forEachChild(node, visit);
    };
    visit(sourceFile);
  }
  return items.sort((left, right) =>
    `${left.file}:${left.line}:${left.name}`.localeCompare(`${right.file}:${right.line}:${right.name}`),
  );
};
