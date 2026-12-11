import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";
import { typescript_comment_exemptions } from "../../../packages/test_quality/exemption";

const ALERT_DIALOG_MODULE = "@/components/ui/alert-dialog";
const DIALOG_MODULE = "@/components/ui/dialog";
const ALLOWED_PURPOSES = new Set(["form", "editor", "detail", "multi-step", "picker"]);
const PURPOSE_RULE = "dialog-purpose";
const EXEMPTION_RULE = "intent-alert-dialog-exempt";
const MODAL_TEMPLATE_EXEMPTION_RULE = "modal-template-exempt";
const ALLOWLIST = new Set([
  "frontend/src/components/ui/alert-dialog.tsx",
  "frontend/src/components/ui/dialog.tsx",
  "frontend/src/components/ui/intent-alert-dialog.tsx",
  "frontend/src/components/layout/modal-templates.tsx",
]);
// regex: justified - parses repository source for repository analysis or contract tooling
const TEST_FILE_PATTERN = /\.(?:test|spec|stories)\.tsx$/;
const INPUT_TAGS = new Set(["form", "input", "select", "textarea", "FormField", "Textarea", "Tabs"]);

interface ImportedContent {
  localNames: Set<string>;
  namespaceNames: Set<string>;
}

const matchingImportBindings = (statement: ts.Statement, moduleName: string): ts.NamedImportBindings | undefined => {
  if (
    !ts.isImportDeclaration(statement) ||
    !ts.isStringLiteral(statement.moduleSpecifier) ||
    statement.moduleSpecifier.text !== moduleName
  ) {
    return undefined;
  }
  return statement.importClause?.namedBindings;
};

const importedContent = (sourceFile: ts.SourceFile, moduleName: string, exportName: string): ImportedContent => {
  const result: ImportedContent = { localNames: new Set(), namespaceNames: new Set() };
  for (const statement of sourceFile.statements) {
    const bindings = matchingImportBindings(statement, moduleName);
    if (bindings && ts.isNamespaceImport(bindings)) result.namespaceNames.add(bindings.name.text);
    if (bindings && ts.isNamedImports(bindings)) {
      for (const element of bindings.elements) {
        if ((element.propertyName ?? element.name).text === exportName) result.localNames.add(element.name.text);
      }
    }
  }
  return result;
};

const tagMatches = (tagName: ts.JsxTagNameExpression, imported: ImportedContent, exportName: string): boolean => {
  if (ts.isIdentifier(tagName)) return imported.localNames.has(tagName.text);
  return (
    ts.isPropertyAccessExpression(tagName) &&
    ts.isIdentifier(tagName.expression) &&
    imported.namespaceNames.has(tagName.expression.text) &&
    tagName.name.text === exportName
  );
};

const markerBefore = (
  sourceFile: ts.SourceFile,
  node: ts.Node,
): { purpose?: string; exempt?: boolean; modalTemplateExempt?: boolean } => {
  const start = Math.max(0, node.getStart() - 240);
  const prefix = sourceFile.text.slice(start, node.getStart());
  const comments = typescript_comment_exemptions(prefix, { includeBlockComments: true }).filter(
    (comment) => comment.exemption !== undefined,
  );
  const purposeComments = comments.filter((comment) => comment.exemption?.rule === PURPOSE_RULE);
  const purpose = purposeComments[purposeComments.length - 1]?.exemption?.reason;
  return {
    purpose,
    exempt: comments.some((comment) => comment.exemption?.rule === EXEMPTION_RULE),
    modalTemplateExempt: comments.some((comment) => comment.exemption?.rule === MODAL_TEMPLATE_EXEMPTION_RULE),
  };
};

const confirmationLike = (element: ts.JsxElement): boolean => {
  let footerButtonCount = 0;
  let hasFooter = false;
  let hasInput = false;
  let hasDestructiveAction = false;

  const visit = (node: ts.Node, inFooter = false): void => {
    const childIsInFooter =
      inFooter || (ts.isJsxElement(node) && node.openingElement.tagName.getText() === "DialogFooter");
    if (ts.isJsxOpeningElement(node) || ts.isJsxSelfClosingElement(node)) {
      const tag = node.tagName.getText();
      if (tag === "Button" && inFooter) {
        footerButtonCount += 1;
        hasDestructiveAction ||= node.attributes.properties.some(
          (attribute) =>
            ts.isJsxAttribute(attribute) &&
            attribute.name.getText() === "variant" &&
            attribute.initializer?.getText().includes("destructive"),
        );
      }
      hasFooter ||= tag === "DialogFooter";
      hasInput ||= INPUT_TAGS.has(tag);
    }
    ts.forEachChild(node, (child) => visit(child, childIsInFooter));
  };
  ts.forEachChild(element, visit);
  return !hasInput && hasFooter && (hasDestructiveAction || footerButtonCount >= 2);
};

const issueAt = (
  rootDir: string,
  filePath: string,
  sourceFile: ts.SourceFile,
  node: ts.Node,
  message: string,
): Issue => {
  const { line, character } = sourceFile.getLineAndCharacterOfPosition(node.getStart());
  return {
    file: path.relative(rootDir, filePath).replaceAll(path.sep, "/"),
    line: line + 1,
    column: character + 1,
    message,
  };
};

const checkAlertDialogImports = (
  rootDir: string,
  filePath: string,
  sourceFile: ts.SourceFile,
  imported: ImportedContent,
): Issue[] => {
  if (imported.localNames.size === 0 && imported.namespaceNames.size === 0) return [];
  const importNode = sourceFile.statements.find(
    (statement) =>
      ts.isImportDeclaration(statement) &&
      ts.isStringLiteral(statement.moduleSpecifier) &&
      statement.moduleSpecifier.text === ALERT_DIALOG_MODULE,
  );
  if (!importNode || markerBefore(sourceFile, importNode).exempt) return [];
  return [
    issueAt(
      rootDir,
      filePath,
      sourceFile,
      importNode,
      "Product code must use IntentAlertDialog instead of importing AlertDialogContent directly.",
    ),
  ];
};

const checkDialogElement = (
  rootDir: string,
  filePath: string,
  sourceFile: ts.SourceFile,
  element: ts.JsxElement,
): Issue | undefined => {
  const marker = markerBefore(sourceFile, element.openingElement);
  if (marker.exempt) return undefined;
  if (!marker.purpose || !ALLOWED_PURPOSES.has(marker.purpose)) {
    return issueAt(
      rootDir,
      filePath,
      sourceFile,
      element.openingElement,
      marker.purpose
        ? `DialogContent purpose "${marker.purpose}" is not allowed; confirmations must use IntentAlertDialog.`
        : "DialogContent requires a `lint: dialog-purpose - <purpose>` JSX comment immediately above it.",
    );
  }
  if (confirmationLike(element)) {
    return issueAt(
      rootDir,
      filePath,
      sourceFile,
      element.openingElement,
      "This DialogContent looks like a simple confirmation; use IntentAlertDialog or a reasoned exemption.",
    );
  }
  if (marker.modalTemplateExempt) return undefined;
  return issueAt(
    rootDir,
    filePath,
    sourceFile,
    element.openingElement,
    "Product dialogs must use a modal template; add a reasoned `lint: modal-template-exempt - <reason>` only for custom modal workspaces.",
  );
};

const checkDialogContent = (
  rootDir: string,
  filePath: string,
  sourceFile: ts.SourceFile,
  imported: ImportedContent,
): Issue[] => {
  const issues: Issue[] = [];
  const visit = (node: ts.Node): void => {
    if (ts.isJsxElement(node) && tagMatches(node.openingElement.tagName, imported, "DialogContent")) {
      const dialogIssue = checkDialogElement(rootDir, filePath, sourceFile, node);
      if (dialogIssue) issues.push(dialogIssue);
    }
    ts.forEachChild(node, visit);
  };
  ts.forEachChild(sourceFile, visit);
  return issues;
};

const checkFile = (rootDir: string, filePath: string): Issue[] => {
  const relativePath = path.relative(rootDir, filePath).replaceAll(path.sep, "/");
  if (ALLOWLIST.has(relativePath) || TEST_FILE_PATTERN.test(filePath)) return [];

  const sourceFile = ts.createSourceFile(
    filePath,
    fs.readFileSync(filePath, "utf8"),
    ts.ScriptTarget.Latest,
    true,
    ts.ScriptKind.TSX,
  );
  const alertContent = importedContent(sourceFile, ALERT_DIALOG_MODULE, "AlertDialogContent");
  const dialogContent = importedContent(sourceFile, DIALOG_MODULE, "DialogContent");
  return [
    ...checkAlertDialogImports(rootDir, filePath, sourceFile, alertContent),
    ...checkDialogContent(rootDir, filePath, sourceFile, dialogContent),
  ];
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  const sourceRoot = path.join(rootDir, "frontend", "src");
  if (!fs.existsSync(sourceRoot)) return [];
  return collectRepositoryFiles([sourceRoot], { extensions: [".tsx"] }).flatMap((filePath) =>
    checkFile(rootDir, filePath),
  );
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "All product dialogs use IntentAlertDialog or declare an allowed dialog purpose.");
}
