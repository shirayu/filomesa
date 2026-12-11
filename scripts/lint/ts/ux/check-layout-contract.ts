import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";
import { typescript_comment_exemptions } from "../../../packages/test_quality/exemption";
import { checkSharedTableSource } from "./table-scroll-contract";

const MODAL_TEMPLATE_MODULE = "@/components/layout/modal-templates";
const TABLE_MODULE = "@/components/ui/table";
const MODAL_TEMPLATE_NAMES = new Set(["DetailModalTemplate", "FormModalTemplate", "PickerModalTemplate"]);
const TABLE_MODES = new Set(["fit", "adaptive", "scroll"]);
const MODAL_LAYOUT_EXEMPTION_RULE = "modal-layout-exempt";
const STRUCTURAL_CLASS_PREFIXES = [
  "w-",
  "min-w-",
  "max-w-",
  "h-",
  "min-h-",
  "max-h-",
  "m-",
  "mx-",
  "my-",
  "mt-",
  "mr-",
  "mb-",
  "ml-",
  "p-",
  "px-",
  "py-",
  "pt-",
  "pr-",
  "pb-",
  "pl-",
  "gap-",
  "space-",
  "overflow-",
  "inset-",
  "top-",
  "right-",
  "bottom-",
  "left-",
] as const;

const STRUCTURAL_CLASS_NAMES = new Set([
  "static",
  "fixed",
  "absolute",
  "relative",
  "sticky",
  "block",
  "inline",
  "inline-block",
  "inline-flex",
  "inline-grid",
  "flex",
  "grid",
  "hidden",
  "contents",
  "table",
]);

type ImportedBindings = {
  localNames: Set<string>;
  namespaceNames: Set<string>;
};

const addImportedBindings = (
  result: ImportedBindings,
  namedBindings: ts.NamedImportBindings | undefined,
  exportNames: Set<string>,
): void => {
  if (!namedBindings) return;
  if (ts.isNamespaceImport(namedBindings)) {
    result.namespaceNames.add(namedBindings.name.text);
    return;
  }
  for (const element of namedBindings.elements) {
    if (exportNames.has((element.propertyName ?? element.name).text)) {
      result.localNames.add(element.name.text);
    }
  }
};

const importedBindings = (
  sourceFile: ts.SourceFile,
  moduleName: string,
  exportNames: Set<string>,
): ImportedBindings => {
  const result: ImportedBindings = { localNames: new Set(), namespaceNames: new Set() };
  for (const statement of sourceFile.statements) {
    if (
      !ts.isImportDeclaration(statement) ||
      !ts.isStringLiteral(statement.moduleSpecifier) ||
      statement.moduleSpecifier.text !== moduleName
    ) {
      continue;
    }
    addImportedBindings(result, statement.importClause?.namedBindings, exportNames);
  }
  return result;
};

const tagMatches = (
  tagName: ts.JsxTagNameExpression,
  imported: ImportedBindings,
  exportNames: Set<string>,
): boolean => {
  if (ts.isIdentifier(tagName)) return imported.localNames.has(tagName.text);
  return (
    ts.isPropertyAccessExpression(tagName) &&
    ts.isIdentifier(tagName.expression) &&
    imported.namespaceNames.has(tagName.expression.text) &&
    exportNames.has(tagName.name.text)
  );
};

const jsxAttribute = (node: ts.JsxOpeningLikeElement, name: string): ts.JsxAttribute | undefined => {
  const property = node.attributes.properties.find(
    (attribute): attribute is ts.JsxAttribute =>
      ts.isJsxAttribute(attribute) && ts.isIdentifier(attribute.name) && attribute.name.text === name,
  );
  return property;
};

const staticStringLiterals = (node: ts.Node | undefined): string[] => {
  if (!node) return [];
  const values: string[] = [];
  const visit = (child: ts.Node): void => {
    if (ts.isStringLiteral(child) || ts.isNoSubstitutionTemplateLiteral(child)) {
      values.push(child.text);
    }
    ts.forEachChild(child, visit);
  };
  visit(node);
  return values;
};

const attributeValues = (attribute: ts.JsxAttribute | undefined): string[] => {
  if (!attribute?.initializer) return [];
  return staticStringLiterals(attribute.initializer);
};

const normalizedClassToken = (token: string): string => {
  const withoutVariants = token.split(":").at(-1) ?? token;
  return withoutVariants.startsWith("-") ? withoutVariants.slice(1) : withoutVariants;
};

const findStructuralClass = (value: string): string | undefined => {
  const tokens = value
    .split(" ")
    .flatMap((part) => part.split("\n"))
    .flatMap((part) => part.split("\t"))
    .filter(Boolean);
  for (const token of tokens) {
    const normalized = normalizedClassToken(token);
    if (
      STRUCTURAL_CLASS_NAMES.has(normalized) ||
      STRUCTURAL_CLASS_PREFIXES.some((prefix) => normalized.startsWith(prefix))
    ) {
      return token;
    }
  }
  return undefined;
};

const issueAt = (
  rootDir: string,
  filePath: string,
  sourceFile: ts.SourceFile,
  node: ts.Node,
  message: string,
): Issue => {
  const { line, character } = sourceFile.getLineAndCharacterOfPosition(node.getStart(sourceFile));
  return {
    file: path.relative(rootDir, filePath).replaceAll(path.sep, "/"),
    line: line + 1,
    column: character + 1,
    message,
  };
};

const modalLayoutExemption = (sourceFile: ts.SourceFile, node: ts.Node): { present: boolean; valid: boolean } => {
  const prefix = sourceFile.text.slice(Math.max(0, node.getStart(sourceFile) - 500), node.getStart(sourceFile));
  const marker = typescript_comment_exemptions(prefix, { includeBlockComments: true }).find((comment) =>
    prefix.slice(comment.start, comment.end).includes(`lint: ${MODAL_LAYOUT_EXEMPTION_RULE}`),
  );
  if (!marker) return { present: false, valid: false };

  const rawComment = prefix.slice(marker.start, marker.end);
  const commentBody = rawComment.startsWith("/*") ? rawComment.slice(2, -2).trim() : rawComment.slice(2).trim();
  const parts = commentBody.split(";").map((part) => part.trim());
  const directive = parts.find((part) => part.startsWith(`lint: ${MODAL_LAYOUT_EXEMPTION_RULE}`));
  const reasonCandidate = directive?.slice(`lint: ${MODAL_LAYOUT_EXEMPTION_RULE}`.length).trim();
  const reason = reasonCandidate?.startsWith("-") ? reasonCandidate.slice(1).trim() : undefined;
  if (!reason) return { present: true, valid: false };

  const fields = new Map<string, string>();
  for (const segment of parts) {
    const separator = segment.indexOf("=");
    if (separator === -1) continue;
    fields.set(segment.slice(0, separator).trim(), segment.slice(separator + 1).trim());
  }
  const [description] = reason.split(";", 1);
  const valid = Boolean(description?.trim() && fields.get("owner") && fields.get("follow-up"));
  return { present: true, valid };
};

const checkTable = (
  rootDir: string,
  filePath: string,
  sourceFile: ts.SourceFile,
  element: ts.JsxOpeningLikeElement,
): Issue[] => {
  const mode = jsxAttribute(element, "responsiveMode");
  const legacyFit = jsxAttribute(element, "fitToWidth");
  if (legacyFit) {
    return [
      issueAt(
        rootDir,
        filePath,
        sourceFile,
        legacyFit,
        "Table uses the closed responsiveMode contract; replace fitToWidth.",
      ),
    ];
  }
  if (!mode) {
    return [
      issueAt(
        rootDir,
        filePath,
        sourceFile,
        element,
        'Table requires an explicit responsiveMode: "fit", "adaptive", or "scroll".',
      ),
    ];
  }
  const values = attributeValues(mode);
  if (values.length !== 1 || !TABLE_MODES.has(values[0] ?? "")) {
    return [
      issueAt(
        rootDir,
        filePath,
        sourceFile,
        mode,
        'Table responsiveMode must be one of "fit", "adaptive", or "scroll".',
      ),
    ];
  }
  return [];
};

const checkModalWidth = (
  rootDir: string,
  filePath: string,
  sourceFile: ts.SourceFile,
  element: ts.JsxOpeningLikeElement,
): Issue | undefined => {
  const width = jsxAttribute(element, "width");
  if (!width) return undefined;
  const values = attributeValues(width);
  if (values.length !== 1 || !new Set(["sm", "md", "lg", "xl", "full"]).has(values[0] ?? "")) {
    return issueAt(
      rootDir,
      filePath,
      sourceFile,
      width,
      'Modal width must use the named "sm", "md", "lg", "xl", or "full" family.',
    );
  }
  return undefined;
};

const checkModalClassAttribute = (
  rootDir: string,
  filePath: string,
  sourceFile: ts.SourceFile,
  attributeName: string,
  attribute: ts.JsxAttribute,
  exemptionValid: boolean,
): Issue | undefined => {
  const values = attributeValues(attribute);
  if (values.length === 0 && !exemptionValid) {
    return issueAt(
      rootDir,
      filePath,
      sourceFile,
      attribute,
      `Modal ${attributeName} must be statically inspectable or use a complete modal-layout exemption.`,
    );
  }
  const forbidden = values.map(findStructuralClass).find((value) => value !== undefined);
  if (forbidden && !exemptionValid) {
    return issueAt(
      rootDir,
      filePath,
      sourceFile,
      attribute,
      `Modal ${attributeName} must not override structural class "${forbidden}"; use the template contract.`,
    );
  }
  return undefined;
};

const checkModal = (
  rootDir: string,
  filePath: string,
  sourceFile: ts.SourceFile,
  element: ts.JsxOpeningLikeElement,
): Issue[] => {
  const exemption = modalLayoutExemption(sourceFile, element);
  if (exemption.present && !exemption.valid) {
    return [
      issueAt(
        rootDir,
        filePath,
        sourceFile,
        element,
        "Modal layout exemptions require a reason, owner, and follow-up field.",
      ),
    ];
  }
  const widthIssue = checkModalWidth(rootDir, filePath, sourceFile, element);
  if (widthIssue) return [widthIssue];
  for (const attributeName of ["className", "bodyClassName"]) {
    const attribute = jsxAttribute(element, attributeName);
    if (!attribute) continue;
    const issue = checkModalClassAttribute(rootDir, filePath, sourceFile, attributeName, attribute, exemption.valid);
    if (issue) return [issue];
  }
  return [];
};

const checkFile = (rootDir: string, filePath: string): Issue[] => {
  if ([".test.tsx", ".spec.tsx", ".stories.tsx"].some((suffix) => filePath.endsWith(suffix))) return [];

  const sourceFile = ts.createSourceFile(
    filePath,
    fs.readFileSync(filePath, "utf8"),
    ts.ScriptTarget.Latest,
    true,
    ts.ScriptKind.TSX,
  );
  const modalBindings = importedBindings(sourceFile, MODAL_TEMPLATE_MODULE, MODAL_TEMPLATE_NAMES);
  const tableBindings = importedBindings(sourceFile, TABLE_MODULE, new Set(["Table"]));
  if (
    modalBindings.localNames.size === 0 &&
    modalBindings.namespaceNames.size === 0 &&
    tableBindings.localNames.size === 0
  ) {
    return [];
  }

  const issues: Issue[] = [];
  const visit = (node: ts.Node): void => {
    if (ts.isJsxElement(node) || ts.isJsxSelfClosingElement(node)) {
      const openingElement = ts.isJsxElement(node) ? node.openingElement : node;
      if (tagMatches(openingElement.tagName, tableBindings, new Set(["Table"]))) {
        issues.push(...checkTable(rootDir, filePath, sourceFile, openingElement));
      }
      if (tagMatches(openingElement.tagName, modalBindings, MODAL_TEMPLATE_NAMES)) {
        issues.push(...checkModal(rootDir, filePath, sourceFile, openingElement));
      }
    }
    ts.forEachChild(node, visit);
  };
  ts.forEachChild(sourceFile, visit);
  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  const sourceRoot = path.join(rootDir, "frontend", "src");
  if (!fs.existsSync(sourceRoot)) return [];
  return [
    ...checkSharedTableSource(rootDir),
    ...collectRepositoryFiles([sourceRoot], { extensions: [".tsx"] }).flatMap((filePath) =>
      checkFile(rootDir, filePath),
    ),
  ];
};

if (isCli(import.meta.url)) {
  void runCli(
    runCheck,
    "Frontend tables use named modes, leave vertical scrolling to their surface, and preserve modal structure.",
  );
}
