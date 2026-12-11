import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

// FormField's `type` prop is intentionally constrained by TypeScript to the field's own
// react-hook-form value type (see frontend/src/components/ui/form-field.tsx) so a zod
// z.number() field can't be silently wired to a "text" input that submits a raw string
// (the bug this lint guards against). That guarantee only holds if callers pass a string
// literal for `type` and don't route around it with a cast or a suppression comment.

const issues: Issue[] = [];
let currentRootDir = process.cwd();

const isExcludedPath = (filePath: string, rootDir: string): boolean => {
  // regex: justified - parses repository source for repository analysis or contract tooling
  const rel = path.relative(rootDir, filePath).replace(/\\/g, "/");
  return rel.startsWith("frontend/src/types/api") || rel === "frontend/src/components/ui/form-field.tsx";
};

const findTypeAttribute = (attrs: ts.JsxAttributes): ts.JsxAttribute | undefined => {
  for (const attr of attrs.properties) {
    if (ts.isJsxAttribute(attr) && ts.isIdentifier(attr.name) && attr.name.text === "type") {
      return attr;
    }
  }
  return undefined;
};

const checkFormFieldElement = (
  node: ts.JsxOpeningElement | ts.JsxSelfClosingElement,
  sourceFile: ts.SourceFile,
  filePath: string,
  rootDir: string,
): void => {
  const tagName = node.tagName.getText(sourceFile);
  if (tagName !== "FormField") return;

  const typeAttr = findTypeAttribute(node.attributes);
  if (!typeAttr?.initializer || !ts.isJsxExpression(typeAttr.initializer)) return;
  const expr = typeAttr.initializer.expression;
  if (!expr) return;

  // A string literal (`type="number"`) is exactly what the compile-time check expects
  // and needs no further scrutiny here. Anything else — a computed expression or a cast
  // (`as`) — routes around that check, so it's always a violation.
  if (ts.isStringLiteral(expr)) return;

  const { line, character } = sourceFile.getLineAndCharacterOfPosition(typeAttr.getStart());
  issues.push({
    file: path.relative(rootDir, filePath),
    line: line + 1,
    column: character + 1,
    message:
      '<FormField type={...}> must be a string literal (e.g. type="number") so TypeScript can verify it ' +
      "matches the field's react-hook-form value type. A computed value or cast defeats that check.",
  });
};

const checkFileForSuppressions = (
  content: string,
  sourceFile: ts.SourceFile,
  filePath: string,
  rootDir: string,
): void => {
  const lines = content.split("\n");
  lines.forEach((lineText, idx) => {
    // regex: justified - parses repository source for repository analysis or contract tooling
    if (!/@ts-(expect-error|ignore)/.test(lineText)) return;
    const nextLine = lines[idx + 1] ?? "";
    // regex: justified - parses repository source for repository analysis or contract tooling
    if (!/<FormField\b/.test(nextLine) && !/<FormField\b/.test(lineText)) return;
    issues.push({
      file: path.relative(rootDir, filePath),
      line: idx + 1,
      column: 1,
      message:
        "@ts-expect-error/@ts-ignore next to <FormField> suppresses the compile-time check that a field's " +
        "type= matches its react-hook-form value type. Fix the underlying mismatch instead of suppressing it.",
    });
  });
  void sourceFile;
};

const checkFile = (filePath: string, rootDir: string): void => {
  if (isExcludedPath(filePath, rootDir)) return;

  const content = fs.readFileSync(filePath, "utf8");
  const sourceFile = ts.createSourceFile(filePath, content, ts.ScriptTarget.Latest, true);

  const visit = (node: ts.Node): void => {
    if (ts.isJsxSelfClosingElement(node) || ts.isJsxOpeningElement(node)) {
      checkFormFieldElement(node, sourceFile, filePath, rootDir);
    }
    ts.forEachChild(node, visit);
  };

  ts.forEachChild(sourceFile, visit);
  checkFileForSuppressions(content, sourceFile, filePath, rootDir);
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  issues.splice(0, issues.length);
  currentRootDir = rootDir;
  const targetDir = path.join(rootDir, "frontend", "src");

  const files = collectRepositoryFiles([targetDir], {
    extensions: [".tsx"],
    includeFile: (filePath) => !filePath.endsWith(".test.tsx"),
  });
  for (const file of files) {
    checkFile(file, currentRootDir);
  }

  return issues;
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "No FormField type= escape hatches detected in frontend code.");
}
