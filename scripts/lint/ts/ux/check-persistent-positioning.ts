import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

// regex: justified - parses repository source for repository analysis or contract tooling
const PERSISTENT_CLASS_PATTERN = /\b(?:sticky|fixed)\b/;

const ALLOWED_RELATIVE_FILES = new Set([
  "frontend/src/components/layout/layout-tokens.ts",
  "frontend/src/components/ui/alert-dialog.tsx",
  "frontend/src/components/ui/dialog.tsx",
  "frontend/src/components/ui/image-lightbox-overlay.tsx",
  "frontend/src/components/ui/sheet.tsx",
  "frontend/src/components/ui/table.tsx",
  "frontend/src/features/auth/components/AuthExpiredOverlay.tsx",
  "frontend/src/features/chat/attachments/ImageDropDimmingBackdrop.tsx",
  "frontend/src/features/chat/components/layout/chat-layout-tokens.ts",
  "frontend/src/features/models/components/model-layout-tokens.ts",
  "frontend/src/utils/clipboard.ts",
]);

const toRelativePath = (rootDir: string, filePath: string): string =>
  path.relative(rootDir, filePath).replaceAll(path.sep, "/");

const isTargetFile = (entryName: string): boolean => {
  // regex: justified - parses repository source for repository analysis or contract tooling
  if (!/\.(ts|tsx)$/.test(entryName)) {
    return false;
  }
  return !entryName.endsWith(".d.ts") && !entryName.endsWith(".test.ts") && !entryName.endsWith(".test.tsx");
};

const getStringLiteralText = (node: ts.Node): string | null => {
  if (ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node)) {
    return node.text;
  }
  return null;
};

const collectFileIssues = (rootDir: string, filePath: string): Issue[] => {
  const relativePath = toRelativePath(rootDir, filePath);
  if (ALLOWED_RELATIVE_FILES.has(relativePath)) {
    return [];
  }

  const content = fs.readFileSync(filePath, "utf8");
  const sourceFile = ts.createSourceFile(filePath, content, ts.ScriptTarget.Latest, true);
  const issues: Issue[] = [];

  const visit = (node: ts.Node): void => {
    const literalText = getStringLiteralText(node);
    if (literalText && PERSISTENT_CLASS_PATTERN.test(literalText)) {
      const { line, character } = sourceFile.getLineAndCharacterOfPosition(node.getStart(sourceFile));
      issues.push({
        file: relativePath,
        line: line + 1,
        column: character + 1,
        message:
          'Persistent positioning classes ("sticky" or "fixed") must live behind an owning layout token, ' +
          "surface primitive, or a narrow allowlist entry.",
      });
    }
    ts.forEachChild(node, visit);
  };

  ts.forEachChild(sourceFile, visit);
  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  const targetDir = path.join(rootDir, "frontend", "src");
  if (!fs.existsSync(targetDir)) {
    return [];
  }
  return collectRepositoryFiles([targetDir], {
    includeFile: (filePath) => isTargetFile(path.basename(filePath)),
  }).flatMap((filePath) => collectFileIssues(rootDir, filePath));
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "Persistent positioning classes are owned by approved layout surfaces.");
}
