import fs from "node:fs/promises";
import path from "node:path";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";

const dialogFilePath = path.join(process.cwd(), "frontend/src/components/layout/sidebar/KeyboardShortcutsContent.tsx");
const constantsFilePath = path.join(process.cwd(), "frontend/src/constants/chatShortcuts.ts");

const REQUIRED_DIALOG_IMPORTS = [
  "CHAT_SHORTCUT_DEFINITIONS",
  "GLOBAL_SEARCH_SHORTCUT",
  "CHAT_SHORTCUT_DISPLAY_ONLY",
] as const;

type ShortcutCoverageIssue = Issue;

function hasImport(content: string, symbol: string): boolean {
  // regex: justified - parses repository source for repository analysis or contract tooling
  const importRegex = new RegExp(
    `import\\s*\\{[\\s\\S]*\\b${symbol}\\b[\\s\\S]*\\}\\s*from\\s*["']@\\/constants\\/chatShortcuts["']`,
    "m",
  );
  return importRegex.test(content);
}

function hasDefinitionListReference(content: string, symbol: string): boolean {
  // regex: justified - parses repository source for repository analysis or contract tooling
  const definitionListRegex = /const\s+definitionList\s*=\s*useMemo\(\s*\(\)\s*=>\s*\[([\s\S]*?)\]/m;
  const matched = content.match(definitionListRegex);
  if (!matched?.[1]) {
    return false;
  }
  return matched[1].includes(symbol);
}

function hasDisplayListFromDefinitionList(content: string): boolean {
  const consumesEachDefinition =
    // regex: justified - parses repository source for repository analysis or contract tooling
    /definitionList\.(?:map|forEach)\(\s*\(definition\)\s*=>|for\s*\(\s*const\s+definition\s+of\s+definitionList\s*\)/m;
  return consumesEachDefinition.test(content);
}

export const validateShortcutCoverage = (dialogContent: string, constantsContent: string): ShortcutCoverageIssue[] => {
  const issues: ShortcutCoverageIssue[] = [];

  // Fail early when constants file shape changes unexpectedly.
  for (const symbol of REQUIRED_DIALOG_IMPORTS) {
    // regex: justified - parses repository source for repository analysis or contract tooling
    if (!new RegExp(`export\\s+const\\s+${symbol}\\b`).test(constantsContent)) {
      issues.push({ file: constantsFilePath, message: `Missing export in chatShortcuts.ts: ${symbol}` });
    }
  }

  const missingImports = REQUIRED_DIALOG_IMPORTS.filter((symbol) => !hasImport(dialogContent, symbol));
  if (missingImports.length > 0) {
    for (const symbol of missingImports) {
      issues.push({
        file: dialogFilePath,
        message: `KeyboardShortcutsDialog is missing required shortcut import: ${symbol}`,
      });
    }
  }

  const missingDefinitionRefs = REQUIRED_DIALOG_IMPORTS.filter(
    (symbol) => !hasDefinitionListReference(dialogContent, symbol),
  );
  if (missingDefinitionRefs.length > 0) {
    for (const symbol of missingDefinitionRefs) {
      issues.push({ file: dialogFilePath, message: `definitionList is missing required shortcut source: ${symbol}` });
    }
  }

  if (!hasDisplayListFromDefinitionList(dialogContent)) {
    issues.push({
      file: dialogFilePath,
      message: "displayShortcuts must be built from definitionList to avoid shortcut documentation drift.",
    });
  }

  return issues;
};

export const runCheck = async (): Promise<ShortcutCoverageIssue[]> => {
  const [dialogContent, constantsContent] = await Promise.all([
    fs.readFile(dialogFilePath, "utf-8"),
    fs.readFile(constantsFilePath, "utf-8"),
  ]);

  return validateShortcutCoverage(dialogContent, constantsContent);
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "Shortcut coverage check passed.");
}
