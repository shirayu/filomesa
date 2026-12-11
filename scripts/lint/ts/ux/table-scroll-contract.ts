import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";

const TABLE_SOURCE = "frontend/src/components/ui/table.tsx";
const VERTICAL_SCROLL_CLASSES = new Set(["overflow-auto", "overflow-scroll", "overflow-y-auto", "overflow-y-scroll"]);

export const checkSharedTableSource = (rootDir: string): Issue[] => {
  const filePath = path.join(rootDir, TABLE_SOURCE);
  if (!fs.existsSync(filePath)) return [];

  const sourceFile = ts.createSourceFile(
    filePath,
    fs.readFileSync(filePath, "utf8"),
    ts.ScriptTarget.Latest,
    true,
    ts.ScriptKind.TSX,
  );
  const issues: Issue[] = [];
  const visit = (node: ts.Node): void => {
    if (ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node)) {
      const forbiddenClass = node.text
        .split(" ")
        .flatMap((value) => value.split("\n"))
        .find((className) => className.startsWith("max-h-") || VERTICAL_SCROLL_CLASSES.has(className));
      if (forbiddenClass) {
        const { line, character } = sourceFile.getLineAndCharacterOfPosition(node.getStart(sourceFile));
        issues.push({
          file: path.relative(rootDir, filePath).replaceAll(path.sep, "/"),
          line: line + 1,
          column: character + 1,
          message: `Shared Table container must not own vertical scrolling through "${forbiddenClass}".`,
        });
      }
    }
    ts.forEachChild(node, visit);
  };
  ts.forEachChild(sourceFile, visit);
  return issues;
};
