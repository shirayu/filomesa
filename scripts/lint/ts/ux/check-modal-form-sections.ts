import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";
import { typescript_comment_exemptions } from "../../../packages/test_quality/exemption";

const MODAL_TEMPLATE_MODULE = "@/components/layout/modal-templates";
const FORM_MODAL_TEMPLATE_NAME = "FormModalTemplate";
const MODAL_FORM_BODY_NAME = "ModalFormBody";
const MODAL_FORM_SECTION_NAME = "ModalFormSection";
const MODAL_FORM_SECTION_EXEMPTION_RULE = "modal-form-section-exempt";

const FIELD_COMPONENT_NAMES = new Set([
  "FormField",
  "Input",
  "Checkbox",
  "Textarea",
  "Select",
  "RadioGroup",
  "ApiKeyScopeSelector",
  "UserExpirationField",
  "GroupField",
  "PasswordRequirements",
  "ProviderConnectionCheckSection",
]);

type ImportedBindings = {
  localNames: Set<string>;
  namespaceNames: Set<string>;
};

const emptyBindings = (): ImportedBindings => ({ localNames: new Set(), namespaceNames: new Set() });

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
  const result = emptyBindings();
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

const tagMatches = (tagName: ts.JsxTagNameExpression, imported: ImportedBindings, exportNames: Set<string>) => {
  if (ts.isIdentifier(tagName)) return imported.localNames.has(tagName.text);
  return (
    ts.isPropertyAccessExpression(tagName) &&
    ts.isIdentifier(tagName.expression) &&
    imported.namespaceNames.has(tagName.expression.text) &&
    exportNames.has(tagName.name.text)
  );
};

const openingElementOf = (node: ts.JsxElement | ts.JsxSelfClosingElement): ts.JsxOpeningLikeElement =>
  ts.isJsxElement(node) ? node.openingElement : node;

const localComponentName = (node: ts.JsxElement | ts.JsxSelfClosingElement): string | undefined => {
  const tagName = openingElementOf(node).tagName;
  if (ts.isIdentifier(tagName)) return tagName.text;
  if (ts.isPropertyAccessExpression(tagName) && ts.isIdentifier(tagName.name)) return tagName.name.text;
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

const hasExemption = (sourceFile: ts.SourceFile, node: ts.Node): boolean => {
  const start = node.getStart(sourceFile);
  const prefix = sourceFile.text.slice(Math.max(0, start - 300), start);
  return typescript_comment_exemptions(prefix, { includeBlockComments: true }).some((comment) => {
    const body = prefix.slice(comment.start, comment.end);
    if (!body.includes(`lint: ${MODAL_FORM_SECTION_EXEMPTION_RULE}`)) return false;
    const commentBody = body.startsWith("/*") ? body.slice(2, -2).trim() : body.slice(2).trim();
    const parts = commentBody.split(";").map((part) => part.trim());
    const directive = parts.find((part) => part.startsWith(`lint: ${MODAL_FORM_SECTION_EXEMPTION_RULE}`));
    const reasonCandidate = directive?.slice(`lint: ${MODAL_FORM_SECTION_EXEMPTION_RULE}`.length).trim();
    const reason = reasonCandidate?.startsWith("-") ? reasonCandidate.slice(1).trim() : undefined;
    if (!reason) return false;
    const fields = new Map<string, string>();
    for (const segment of parts) {
      const separator = segment.indexOf("=");
      if (separator === -1) continue;
      fields.set(segment.slice(0, separator).trim(), segment.slice(separator + 1).trim());
    }
    const [description] = reason.split(";", 1);
    return Boolean(description?.trim() && fields.get("owner") && fields.get("follow-up"));
  });
};

const isFieldsetElement = (node: ts.JsxElement | ts.JsxSelfClosingElement): boolean => {
  const tagName = openingElementOf(node).tagName;
  return ts.isIdentifier(tagName) && tagName.text === "fieldset";
};

const findFieldsetIssues = (rootDir: string, filePath: string, sourceFile: ts.SourceFile, root: ts.Node): Issue[] => {
  const issues: Issue[] = [];
  const visit = (node: ts.Node): void => {
    if ((ts.isJsxElement(node) || ts.isJsxSelfClosingElement(node)) && isFieldsetElement(node)) {
      if (!hasExemption(sourceFile, node)) {
        issues.push(
          issueAt(
            rootDir,
            filePath,
            sourceFile,
            node,
            "FormModalTemplate consumers must use ModalFormSection instead of a bespoke fieldset wrapper.",
          ),
        );
      }
      return;
    }
    ts.forEachChild(node, visit);
  };
  ts.forEachChild(root, visit);
  return issues;
};

const findFieldIssuesOutsideSection = (
  rootDir: string,
  filePath: string,
  sourceFile: ts.SourceFile,
  modalFormBody: ts.JsxElement | ts.JsxSelfClosingElement,
): Issue[] => {
  const issues: Issue[] = [];

  const visit = (node: ts.Node): void => {
    if (ts.isJsxElement(node) || ts.isJsxSelfClosingElement(node)) {
      const componentName = localComponentName(node);
      if (componentName === MODAL_FORM_SECTION_NAME) {
        return;
      }
      if (componentName && FIELD_COMPONENT_NAMES.has(componentName)) {
        if (!hasExemption(sourceFile, node)) {
          issues.push(
            issueAt(
              rootDir,
              filePath,
              sourceFile,
              node,
              `${componentName} must be nested under ModalFormSection; ModalFormBody must not place fields directly in its body.`,
            ),
          );
        }
        return;
      }
    }
    ts.forEachChild(node, visit);
  };

  if (ts.isJsxElement(modalFormBody)) {
    for (const child of modalFormBody.children) {
      visit(child);
    }
  }

  return issues;
};

const directModalFormSections = (
  modalFormBody: ts.JsxElement | ts.JsxSelfClosingElement,
  modalFormSectionBindings: ImportedBindings,
): Array<ts.JsxElement | ts.JsxSelfClosingElement> => {
  if (!ts.isJsxElement(modalFormBody)) return [];

  const sections: Array<ts.JsxElement | ts.JsxSelfClosingElement> = [];
  const visit = (node: ts.Node): void => {
    if (ts.isJsxElement(node) || ts.isJsxSelfClosingElement(node)) {
      if (tagMatches(openingElementOf(node).tagName, modalFormSectionBindings, new Set([MODAL_FORM_SECTION_NAME]))) {
        sections.push(node);
      }
      return;
    }
    ts.forEachChild(node, visit);
  };

  for (const child of modalFormBody.children) visit(child);
  return sections;
};

const findSectionTitleIssues = (
  rootDir: string,
  filePath: string,
  sourceFile: ts.SourceFile,
  modalFormBody: ts.JsxElement | ts.JsxSelfClosingElement,
  modalFormSectionBindings: ImportedBindings,
): Issue[] => {
  const sections = directModalFormSections(modalFormBody, modalFormSectionBindings);
  if (sections.length < 2) return [];

  return sections.flatMap((section) => {
    const attributes = openingElementOf(section).attributes.properties;
    const hasTitle = attributes.some(
      (attribute) =>
        ts.isJsxAttribute(attribute) &&
        ts.isIdentifier(attribute.name) &&
        attribute.name.text === "title" &&
        attribute.initializer !== undefined,
    );
    if (hasTitle) return [];
    return [
      issueAt(
        rootDir,
        filePath,
        sourceFile,
        section,
        "ModalFormSection siblings must all provide a title so each multi-section modal group has an h3 heading.",
      ),
    ];
  });
};

const checkFormModalTemplate = (
  rootDir: string,
  filePath: string,
  sourceFile: ts.SourceFile,
  element: ts.JsxElement,
  modalFormBodyBindings: ImportedBindings,
  modalFormSectionBindings: ImportedBindings,
): Issue[] => {
  const issues: Issue[] = [];

  let modalFormBody: ts.JsxElement | ts.JsxSelfClosingElement | undefined;
  const findModalFormBody = (node: ts.Node): void => {
    if (modalFormBody) return;
    if (
      (ts.isJsxElement(node) || ts.isJsxSelfClosingElement(node)) &&
      tagMatches(openingElementOf(node).tagName, modalFormBodyBindings, new Set([MODAL_FORM_BODY_NAME]))
    ) {
      modalFormBody = node;
      return;
    }
    ts.forEachChild(node, findModalFormBody);
  };
  for (const child of element.children) {
    findModalFormBody(child);
  }

  if (!modalFormBody) {
    if (!hasExemption(sourceFile, element)) {
      issues.push(
        issueAt(
          rootDir,
          filePath,
          sourceFile,
          element,
          "FormModalTemplate consumers must render their body through ModalFormBody.",
        ),
      );
    }
    return issues;
  }

  issues.push(...findFieldIssuesOutsideSection(rootDir, filePath, sourceFile, modalFormBody));
  issues.push(...findSectionTitleIssues(rootDir, filePath, sourceFile, modalFormBody, modalFormSectionBindings));
  issues.push(...findFieldsetIssues(rootDir, filePath, sourceFile, element));

  return issues;
};

const checkFile = (rootDir: string, filePath: string): Issue[] => {
  if ([".test.tsx", ".spec.tsx", ".stories.tsx"].some((suffix) => filePath.endsWith(suffix))) return [];
  if (filePath.replaceAll(path.sep, "/").endsWith("components/layout/modal-templates.tsx")) return [];

  const sourceFile = ts.createSourceFile(
    filePath,
    fs.readFileSync(filePath, "utf8"),
    ts.ScriptTarget.Latest,
    true,
    ts.ScriptKind.TSX,
  );

  const templateBindings = importedBindings(sourceFile, MODAL_TEMPLATE_MODULE, new Set([FORM_MODAL_TEMPLATE_NAME]));
  const modalFormBodyBindings = importedBindings(sourceFile, MODAL_TEMPLATE_MODULE, new Set([MODAL_FORM_BODY_NAME]));
  const modalFormSectionBindings = importedBindings(
    sourceFile,
    MODAL_TEMPLATE_MODULE,
    new Set([MODAL_FORM_SECTION_NAME]),
  );
  if (templateBindings.localNames.size === 0 && templateBindings.namespaceNames.size === 0) return [];

  const issues: Issue[] = [];
  const visit = (node: ts.Node): void => {
    if (
      ts.isJsxElement(node) &&
      tagMatches(node.openingElement.tagName, templateBindings, new Set([FORM_MODAL_TEMPLATE_NAME]))
    ) {
      issues.push(
        ...checkFormModalTemplate(rootDir, filePath, sourceFile, node, modalFormBodyBindings, modalFormSectionBindings),
      );
    }
    ts.forEachChild(node, visit);
  };
  ts.forEachChild(sourceFile, visit);
  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  const sourceRoot = path.join(rootDir, "frontend", "src");
  if (!fs.existsSync(sourceRoot)) return [];
  return collectRepositoryFiles([sourceRoot], { extensions: [".tsx"] }).flatMap((filePath) =>
    checkFile(rootDir, filePath),
  );
};

if (isCli(import.meta.url)) {
  void runCli(
    runCheck,
    "FormModalTemplate consumers render their fields inside ModalFormBody/ModalFormSection with no bespoke section wrappers.",
  );
}
