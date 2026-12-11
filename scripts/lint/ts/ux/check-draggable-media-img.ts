import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

const issues: Issue[] = [];
let currentRootDir = process.cwd();

const hasAttribute = (attrs: ts.JsxAttributes, name: string): boolean =>
  attrs.properties.some((attr) => ts.isJsxAttribute(attr) && ts.isIdentifier(attr.name) && attr.name.text === name);

const checkJsxElement = (
  node: ts.JsxOpeningElement | ts.JsxSelfClosingElement,
  sourceFile: ts.SourceFile,
  filePath: string,
): void => {
  const tagName = node.tagName.getText(sourceFile);
  if (tagName !== "img") return;
  if (hasAttribute(node.attributes, "draggable")) return;

  const { line, character } = sourceFile.getLineAndCharacterOfPosition(node.getStart());
  issues.push({
    file: path.relative(currentRootDir, filePath),
    line: line + 1,
    column: character + 1,
    message:
      "<img> is missing an explicit draggable attribute.\n" +
      "  Hint: add draggable={false} for images backed by a media asset URL (display_url, full_url, " +
      "preview_url, previewUrl). Without it, dragging the element lets the browser synthesize a " +
      "virtual file from the image URL, which ImageDropProvider cannot distinguish from a genuine " +
      "external file drop and will re-upload it as a brand-new temporary media asset.",
  });
};

const checkFile = (filePath: string): void => {
  const content = fs.readFileSync(filePath, "utf8");
  const sourceFile = ts.createSourceFile(filePath, content, ts.ScriptTarget.Latest, true);

  const visit = (node: ts.Node): void => {
    if (ts.isJsxSelfClosingElement(node) || ts.isJsxOpeningElement(node)) {
      checkJsxElement(node, sourceFile, filePath);
    }
    ts.forEachChild(node, visit);
  };

  ts.forEachChild(sourceFile, visit);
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
    checkFile(file);
  }

  return issues;
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "No missing-draggable <img> violations detected in frontend code.");
}
