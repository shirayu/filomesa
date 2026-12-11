import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

type StorageApiRule = {
  callee: string;
  kind: "config-object" | "direct-key";
};

type ForbiddenPattern = {
  // Pattern to match (property access like "localStorage.setItem")
  object: string;
  methods?: string[]; // If specified, only these methods are forbidden
  // Error message template (can use {method} placeholder)
  message: string;
  // Suggested alternative
  alternative?: string;
};

// Configuration: Define forbidden patterns here
const FORBIDDEN_PATTERNS: ForbiddenPattern[] = [
  {
    object: "localStorage",
    methods: ["getItem", "setItem", "removeItem", "clear"],
    message: "Direct localStorage access is forbidden. Use the unified storage API instead.",
    alternative:
      'Import from "@/services/storage" (getStorageValue, setStorageValue, removeStorageValue) or "@/hooks/useLocalStorage" for React components.',
  },
  {
    object: "sessionStorage",
    methods: ["getItem", "setItem", "removeItem", "clear"],
    message: "Direct sessionStorage access is forbidden. Use the unified storage API instead.",
    alternative:
      'Import from "@/services/storage" (getSessionStorageValue, setSessionStorageValue, removeSessionStorageValue) instead.',
  },
];

// Files that own direct storage access.
const STORAGE_ALLOWED_FILES = new Set([
  "frontend/src/services/storage.ts", // Implementation file
  "frontend/src/services/storage.test.ts", // Unit tests for the storage implementation
  "frontend/src/hooks/useLocalStorage.ts", // Implementation file
]);

// Clipboard access is limited to its shared helper and that helper's tests.
const CLIPBOARD_ALLOWED_FILES = new Set(["frontend/src/utils/clipboard.ts", "frontend/src/utils/clipboard.test.ts"]);

const CLIPBOARD_RULES = [
  {
    object: "navigator.clipboard",
    property: "writeText",
    message: "Direct navigator.clipboard.writeText usage is forbidden. Use the shared clipboard utility instead.",
  },
] as const;

const FORBIDDEN_CLIPBOARD_COPY_MESSAGE =
  'Direct document.execCommand("copy") usage is forbidden. Use the shared clipboard utility instead.';

const STORAGE_API_RULES: StorageApiRule[] = [
  { callee: "useLocalStorage", kind: "config-object" },
  { callee: "getStorageValue", kind: "config-object" },
  { callee: "setStorageValue", kind: "config-object" },
  { callee: "removeStorageValue", kind: "direct-key" },
  { callee: "hasStorageKey", kind: "direct-key" },
  { callee: "getSessionStorageValue", kind: "config-object" },
  { callee: "setSessionStorageValue", kind: "config-object" },
  { callee: "removeSessionStorageValue", kind: "direct-key" },
  { callee: "hasSessionStorageKey", kind: "direct-key" },
];

const issues: Issue[] = [];
let currentRootDir = process.cwd();

const getRelativeFilePath = (filePath: string): string => {
  const relativePath = path.relative(currentRootDir, filePath);
  // regex: justified - parses repository source for repository analysis or contract tooling
  return relativePath.replace(/\\/g, "/");
};

const reportIssue = (sourceFile: ts.SourceFile, pos: number, message: string, filePath: string) => {
  const { line, character } = sourceFile.getLineAndCharacterOfPosition(pos);
  issues.push({
    file: path.relative(currentRootDir, filePath),
    line: line + 1,
    column: character + 1,
    message,
  });
};

const checkStoragePropertyAccess = (
  node: ts.PropertyAccessExpression,
  sourceFile: ts.SourceFile,
  filePath: string,
  storageAllowed: boolean,
) => {
  if (storageAllowed) {
    return;
  }

  const objectName = node.expression.getText(sourceFile);
  const propertyName = node.name.getText(sourceFile);

  for (const pattern of FORBIDDEN_PATTERNS) {
    if (objectName !== pattern.object || (pattern.methods && !pattern.methods.includes(propertyName))) {
      continue;
    }

    let message = pattern.message.replace("{method}", propertyName);
    if (pattern.alternative) {
      message += `\n    Alternative: ${pattern.alternative}`;
    }

    reportIssue(sourceFile, node.getStart(), message, filePath);
  }
};

const checkClipboardPropertyAccess = (
  node: ts.PropertyAccessExpression,
  sourceFile: ts.SourceFile,
  filePath: string,
  clipboardAllowed: boolean,
) => {
  if (!clipboardAllowed) {
    const objectName = node.expression.getText(sourceFile);
    const propertyName = node.name.getText(sourceFile);
    const clipboardRule = CLIPBOARD_RULES.find(
      ({ object, property }) => objectName === object && propertyName === property,
    );
    if (clipboardRule) {
      reportIssue(sourceFile, node.getStart(), clipboardRule.message, filePath);
    }
  }
};

const checkClipboardExecCommand = (
  node: ts.CallExpression,
  sourceFile: ts.SourceFile,
  filePath: string,
  clipboardAllowed: boolean,
) => {
  if (clipboardAllowed || !ts.isPropertyAccessExpression(node.expression)) {
    return;
  }

  const { expression, name } = node.expression;
  const [command] = node.arguments;
  if (
    expression.getText(sourceFile) === "document" &&
    name.text === "execCommand" &&
    command !== undefined &&
    isStringLiteralLike(command) &&
    command.text === "copy"
  ) {
    reportIssue(sourceFile, node.expression.getStart(), FORBIDDEN_CLIPBOARD_COPY_MESSAGE, filePath);
  }
};

const checkPropertyAccess = (
  node: ts.PropertyAccessExpression,
  sourceFile: ts.SourceFile,
  filePath: string,
  storageAllowed: boolean,
  clipboardAllowed: boolean,
) => {
  checkStoragePropertyAccess(node, sourceFile, filePath, storageAllowed);
  checkClipboardPropertyAccess(node, sourceFile, filePath, clipboardAllowed);
};

const isStringLiteralLike = (node: ts.Node): node is ts.StringLiteral | ts.NoSubstitutionTemplateLiteral => {
  return ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node);
};

const reportStorageKeyIssue = (sourceFile: ts.SourceFile, node: ts.Node, filePath: string) => {
  reportIssue(
    sourceFile,
    node.getStart(),
    'Storage keys must come from STORAGE_KEYS. Define the key in "@/constants/cache" and reference it instead of using a string literal.',
    filePath,
  );
};

const checkDirectStorageKey = (
  firstArg: ts.Expression,
  rule: StorageApiRule,
  sourceFile: ts.SourceFile,
  filePath: string,
) => {
  if (rule.kind === "direct-key" && isStringLiteralLike(firstArg)) {
    reportStorageKeyIssue(sourceFile, firstArg, filePath);
    return true;
  }
  return false;
};

const checkStorageConfigKey = (firstArg: ts.Expression, sourceFile: ts.SourceFile, filePath: string) => {
  if (!ts.isObjectLiteralExpression(firstArg)) {
    return;
  }

  for (const property of firstArg.properties) {
    if (
      ts.isPropertyAssignment(property) &&
      ts.isIdentifier(property.name) &&
      property.name.text === "key" &&
      isStringLiteralLike(property.initializer)
    ) {
      reportStorageKeyIssue(sourceFile, property.initializer, filePath);
    }
  }
};

const checkStorageApiCall = (
  node: ts.CallExpression,
  sourceFile: ts.SourceFile,
  filePath: string,
  storageAllowed: boolean,
) => {
  if (storageAllowed) {
    return;
  }

  const { expression } = node;
  if (!ts.isIdentifier(expression)) {
    return;
  }

  const rule = STORAGE_API_RULES.find(({ callee }) => callee === expression.text);
  if (!rule) {
    return;
  }

  const [firstArg] = node.arguments;
  if (!firstArg) {
    return;
  }

  if (checkDirectStorageKey(firstArg, rule, sourceFile, filePath)) {
    return;
  }
  checkStorageConfigKey(firstArg, sourceFile, filePath);
};

const checkFile = (filePath: string) => {
  const content = fs.readFileSync(filePath, "utf8");
  const sourceFile = ts.createSourceFile(filePath, content, ts.ScriptTarget.Latest, true);
  const relativePath = getRelativeFilePath(filePath);
  const storageAllowed = STORAGE_ALLOWED_FILES.has(relativePath);
  const clipboardAllowed = CLIPBOARD_ALLOWED_FILES.has(relativePath);

  const visit = (node: ts.Node) => {
    // Check for property access expressions (e.g., localStorage.setItem)
    if (ts.isPropertyAccessExpression(node)) {
      checkPropertyAccess(node, sourceFile, filePath, storageAllowed, clipboardAllowed);
    }

    if (ts.isCallExpression(node)) {
      checkStorageApiCall(node, sourceFile, filePath, storageAllowed);
      checkClipboardExecCommand(node, sourceFile, filePath, clipboardAllowed);
    }

    ts.forEachChild(node, visit);
  };

  ts.forEachChild(sourceFile, visit);
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  issues.splice(0, issues.length);
  currentRootDir = rootDir;
  const targetDir = path.join(rootDir, "frontend", "src");

  const files = collectRepositoryFiles([targetDir], { extensions: [".ts", ".tsx"] });
  for (const file of files) {
    checkFile(file);
  }

  return issues;
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "No forbidden usage detected in frontend code.");
}
