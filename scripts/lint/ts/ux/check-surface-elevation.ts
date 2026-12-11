import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

// regex: justified - parses repository source for repository analysis or contract tooling
const TEST_FILE_PATTERN = /\.(?:test|spec|stories)\.tsx?$/;
const RAW_BORDER_PATTERN =
  // regex: justified - parses repository source for repository analysis or contract tooling
  /(?:^|:)border(?:-(?:x|y|s|e|t|r|b|l))?-(?:black|gray-\d{2,3})(?:\/\d{1,3})?$|(?:^|:)border(?:-(?:x|y|s|e|t|r|b|l))?-\[[^\]]+\]$/;
// regex: justified - parses repository source for repository analysis or contract tooling
const BORDER_DIRECTION_PATTERN = /^(?:x|y|s|e|t|r|b|l)$/;
const BORDER_STYLE_UTILITIES = new Set([
  "border-none",
  "border-hidden",
  "border-solid",
  "border-dashed",
  "border-dotted",
  "border-double",
]);
// regex: justified - parses repository source for repository analysis or contract tooling
const NON_VISIBLE_BORDER_PATTERN = /^border-(?:x|y|s|e|t|r|b|l)-0$|^border-0$/;

type StringLikeNode =
  | ts.StringLiteral
  | ts.NoSubstitutionTemplateLiteral
  | ts.TemplateHead
  | ts.TemplateMiddle
  | ts.TemplateTail;

type BorderToken = {
  token: string;
  selectorScope?: string;
  kind: "width" | "color";
};

type SurfaceContract = {
  path: string;
  required: string[];
  forbidden?: string[];
};

const SURFACE_CONTRACTS: SurfaceContract[] = [
  {
    path: "frontend/src/components/ui/card.tsx",
    required: ["border border-border/60"],
    forbidden: ["shadow-sm"],
  },
  {
    path: "frontend/src/components/ui/popover.tsx",
    required: ["border border-border/60", "shadow-lg"],
  },
  {
    path: "frontend/src/components/ui/dialog.tsx",
    required: ["border border-border/60", "shadow-lg"],
  },
  {
    path: "frontend/src/components/ui/alert-dialog.tsx",
    required: ["border border-border/60", "shadow-lg"],
  },
  {
    path: "frontend/src/components/ui/sheet.tsx",
    required: ["border-border/60", "shadow-lg"],
  },
  {
    path: "frontend/src/components/ui/dropdown-menu.tsx",
    required: ["border border-border/60", "shadow-lg"],
  },
  {
    path: "frontend/src/components/ui/select.tsx",
    required: ["border border-border/60", "shadow-lg"],
  },
  {
    path: "frontend/src/components/ui/tooltip.tsx",
    required: ["border border-border/60", "shadow-lg"],
  },
  {
    path: "frontend/src/components/ui/button.tsx",
    required: ["border border-border/60"],
    forbidden: ["shadow-xs"],
  },
];

const toRepoRelative = (rootDir: string, filePath: string): string =>
  path.relative(rootDir, filePath).replaceAll(path.sep, "/");

const issueAt = (rootDir: string, filePath: string, source: string, position: number, message: string): Issue => {
  const before = source.slice(0, Math.max(position, 0));
  return {
    file: toRepoRelative(rootDir, filePath),
    line: before.split("\n").length,
    column: before.length - before.lastIndexOf("\n"),
    message,
  };
};

const selectorScope = (token: string): string | undefined => {
  const separator = token.lastIndexOf(":");
  if (separator === -1) return undefined;
  const prefix = token.slice(0, separator);
  return prefix.startsWith("[") ? prefix : undefined;
};

const utilityName = (token: string): string => token.slice(token.lastIndexOf(":") + 1);

const isPositiveWidthUtility = (utility: string): boolean => {
  if (utility === "border") return true;
  if (NON_VISIBLE_BORDER_PATTERN.test(utility) || BORDER_STYLE_UTILITIES.has(utility)) return false;

  const parts = utility.split("-");
  if (parts[0] !== "border") return false;
  // regex: justified - parses repository source for repository analysis or contract tooling
  if (parts.length === 2 && /^\d+$/.test(parts[1])) return parts[1] !== "0";
  // regex: justified - parses repository source for repository analysis or contract tooling
  if (parts.length === 3 && BORDER_DIRECTION_PATTERN.test(parts[1]) && /^\d+$/.test(parts[2])) {
    return parts[2] !== "0";
  }
  if (parts.length === 2 && BORDER_DIRECTION_PATTERN.test(parts[1])) return true;
  // regex: justified - parses repository source for repository analysis or contract tooling
  return /^border(?:-(?:x|y|s|e|t|r|b|l))?-\[(?:\d|\.\d)/.test(utility);
};

const isBorderColorUtility = (utility: string): boolean => {
  if (!utility.startsWith("border-") || isPositiveWidthUtility(utility) || BORDER_STYLE_UTILITIES.has(utility)) {
    return false;
  }
  if (utility === "border-collapse" || utility.startsWith("border-spacing-")) return false;
  return true;
};

const parseBorderTokens = (text: string): BorderToken[] =>
  text
    // regex: justified - parses repository source for repository analysis or contract tooling
    .split(/\s+/)
    .map((token) => token.trim())
    .filter(Boolean)
    .flatMap((token): BorderToken[] => {
      const utility = utilityName(token);
      if (isPositiveWidthUtility(utility)) {
        return [{ token, selectorScope: selectorScope(token), kind: "width" }];
      }
      if (isBorderColorUtility(utility)) {
        return [{ token, selectorScope: selectorScope(token), kind: "color" }];
      }
      return [];
    });

// regex: justified - parses repository source for repository analysis or contract tooling
const rawBorderTokens = (text: string): string[] => text.split(/\s+/).filter((token) => RAW_BORDER_PATTERN.test(token));

const checkStaticClassFragment = (rootDir: string, filePath: string, source: string, node: StringLikeNode): Issue[] => {
  const tokens = parseBorderTokens(node.text);
  const rawTokens = rawBorderTokens(node.text);
  const issues: Issue[] = rawTokens.map((token) =>
    issueAt(
      rootDir,
      filePath,
      source,
      node.getStart(),
      `Use a semantic border token instead of the raw border class "${token}". Prefer border-border, border-border/60, border-input, or a semantic state token.`,
    ),
  );

  const widthTokens = tokens.filter((token) => token.kind === "width");
  if (widthTokens.length === 0 || rawTokens.length > 0) return issues;

  const colorTokens = tokens.filter((token) => token.kind === "color");
  for (const width of widthTokens) {
    const hasColor = colorTokens.some(
      (color) => width.selectorScope === undefined || color.selectorScope === width.selectorScope,
    );
    if (!hasColor) {
      issues.push(
        issueAt(
          rootDir,
          filePath,
          source,
          node.getStart(),
          `Positive border width "${width.token}" must share this static class fragment with a semantic, status, contextual, or transparent border color token.`,
        ),
      );
    }
  }
  return issues;
};

const checkFile = (rootDir: string, filePath: string): Issue[] => {
  if (TEST_FILE_PATTERN.test(path.basename(filePath))) return [];
  const sourceText = fs.readFileSync(filePath, "utf8");
  if (filePath.endsWith(".css")) {
    const issues: Issue[] = [];
    // regex: justified - parses repository source for repository analysis or contract tooling
    for (const match of sourceText.matchAll(/(?:^|[\s"'`])([^\s"'`]+border[^\s"'`]*)/g)) {
      const token = match[1];
      if (RAW_BORDER_PATTERN.test(token)) {
        issues.push(
          issueAt(
            rootDir,
            filePath,
            sourceText,
            match.index ?? 0,
            `Use a semantic border token instead of the raw border class "${token}".`,
          ),
        );
      }
    }
    return issues;
  }

  const source = ts.createSourceFile(
    filePath,
    sourceText,
    ts.ScriptTarget.Latest,
    true,
    filePath.endsWith(".tsx") ? ts.ScriptKind.TSX : ts.ScriptKind.TS,
  );
  const issues: Issue[] = [];
  const visit = (node: ts.Node): void => {
    if (
      ts.isStringLiteral(node) ||
      ts.isNoSubstitutionTemplateLiteral(node) ||
      ts.isTemplateHead(node) ||
      ts.isTemplateMiddle(node) ||
      ts.isTemplateTail(node)
    ) {
      issues.push(...checkStaticClassFragment(rootDir, filePath, sourceText, node));
    }
    ts.forEachChild(node, visit);
  };
  ts.forEachChild(source, visit);
  return issues;
};

const checkSurfaceContract = (
  rootDir: string,
  filePath: string,
  source: string,
  contract: SurfaceContract,
): Issue[] => {
  const issues: Issue[] = [];
  for (const required of contract.required) {
    if (!source.includes(required)) {
      issues.push(
        issueAt(
          rootDir,
          filePath,
          source,
          0,
          `Surface primitive must include "${required}" so its elevation and border treatment stays standardized.`,
        ),
      );
    }
  }
  for (const forbidden of contract.forbidden ?? []) {
    const position = source.indexOf(forbidden);
    if (position !== -1) {
      issues.push(
        issueAt(
          rootDir,
          filePath,
          source,
          position,
          `Surface primitive must not include "${forbidden}"; use the shared elevation role instead.`,
        ),
      );
    }
  }
  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  const sourceRoot = path.join(rootDir, "frontend", "src");
  const sourceFiles = collectRepositoryFiles([sourceRoot], { extensions: [".css", ".ts", ".tsx"] });
  const issues = sourceFiles.flatMap((filePath) => checkFile(rootDir, filePath));

  for (const contract of SURFACE_CONTRACTS) {
    const filePath = path.join(rootDir, contract.path);
    if (!fs.existsSync(filePath)) continue;
    const source = fs.readFileSync(filePath, "utf8");
    issues.push(...checkSurfaceContract(rootDir, filePath, source, contract));
  }
  return issues;
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "No surface elevation violations detected in frontend code.");
}
