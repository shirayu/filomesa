import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

const SDK_MODULE_NAME = "@/types/api/sdk.gen";
const SAVE_API_NAME = "saveChatSessionApiSessionsPost";
const CHAT_TREE_MODULE_NAME = "@/features/chat/messages/tree";
const FLATTEN_CHAT_TREE_NAME = "flattenChatTree";
const AUTO_SAVE_EFFECT_FILE = "frontend/src/features/chat/facade/useChatPageEffects.autoSave.ts";
const CHAT_PAGE_STATE_FILE = "frontend/src/features/chat/facade/useChatPageState.ts";
const ALLOWED_RELATIVE_FILES = new Set([
  "frontend/src/features/chat/sessions/chatSessionService.ts",
  "frontend/src/features/chat/import-export/useChatImport.ts",
]);
const UI_IMAGE_PART_BOUNDARY_FUNCTIONS = new Map<string, ReadonlySet<string>>([
  ["frontend/src/features/chat/hooks/useImageAttachment.ts", new Set(["buildImageParts"])],
  ["frontend/src/features/chat/messages/hooks/useMessageEditAttachments.ts", new Set(["buildImageParts"])],
  ["frontend/src/features/chat/messages/hooks/messageEditAttachmentUtils.ts", new Set(["pendingEditImageToPart"])],
]);

const toRepoRelative = (rootDir: string, filePath: string): string =>
  // regex: justified - parses repository source for repository analysis or contract tooling
  path.relative(rootDir, filePath).replace(/\\/g, "/");

const isTestFile = (filePath: string): boolean =>
  // regex: justified - parses repository source for repository analysis or contract tooling
  /(^|[\\/])__tests__([\\/])/.test(filePath) || /\.test\.(ts|tsx)$/.test(filePath);

const isAllowedFile = (rootDir: string, filePath: string): boolean =>
  ALLOWED_RELATIVE_FILES.has(toRepoRelative(rootDir, filePath));

const reportIssue = (issues: Issue[], rootDir: string, sourceFile: ts.SourceFile, filePath: string, node: ts.Node) => {
  const { line, character } = sourceFile.getLineAndCharacterOfPosition(node.getStart());
  issues.push({
    file: toRepoRelative(rootDir, filePath),
    line: line + 1,
    column: character + 1,
    message:
      "Do not call saveChatSessionApiSessionsPost outside chatSessionService or the import boundary; use the save payload boundary instead.",
  });
};

const reportRequestOnlyImagePartReturn = (
  issues: Issue[],
  rootDir: string,
  sourceFile: ts.SourceFile,
  filePath: string,
  node: ts.Node,
) => {
  const { line, character } = sourceFile.getLineAndCharacterOfPosition(node.getStart());
  issues.push({
    file: toRepoRelative(rootDir, filePath),
    line: line + 1,
    column: character + 1,
    message:
      "UI image part builders must not return request-only ImagePart; return a renderable image part with representation URLs.",
  });
};

const reportFlattenChatTreeSaveBoundary = (
  issues: Issue[],
  rootDir: string,
  sourceFile: ts.SourceFile,
  filePath: string,
  node: ts.Node,
) => {
  const { line, character } = sourceFile.getLineAndCharacterOfPosition(node.getStart());
  issues.push({
    file: toRepoRelative(rootDir, filePath),
    line: line + 1,
    column: character + 1,
    message:
      "Do not build saveable allMessages from flattenChatTree(chatTree); use selectSaveableMessages at the chat save boundary.",
  });
};

const reportAutoSaveStaleGuard = (
  issues: Issue[],
  rootDir: string,
  sourceFile: ts.SourceFile,
  filePath: string,
  node: ts.Node,
  message: string,
) => {
  const { line, character } = sourceFile.getLineAndCharacterOfPosition(node.getStart());
  issues.push({
    file: toRepoRelative(rootDir, filePath),
    line: line + 1,
    column: character + 1,
    message,
  });
};

const reportForbiddenImport = (
  issues: Issue[],
  rootDir: string,
  sourceFile: ts.SourceFile,
  filePath: string,
  node: ts.ImportDeclaration,
) => {
  if ((node.moduleSpecifier as ts.StringLiteral).text !== SDK_MODULE_NAME) return;

  const namedBindings = node.importClause?.namedBindings;
  if (!namedBindings || !ts.isNamedImports(namedBindings)) return;

  for (const element of namedBindings.elements) {
    if (element.name.text === SAVE_API_NAME || element.propertyName?.text === SAVE_API_NAME) {
      reportIssue(issues, rootDir, sourceFile, filePath, element.name);
    }
  }
};

const importDeclaresFlattenChatTree = (node: ts.ImportDeclaration): boolean => {
  if ((node.moduleSpecifier as ts.StringLiteral).text !== CHAT_TREE_MODULE_NAME) return false;
  const namedBindings = node.importClause?.namedBindings;
  if (!namedBindings || !ts.isNamedImports(namedBindings)) return false;
  return namedBindings.elements.some(
    (element) => element.name.text === FLATTEN_CHAT_TREE_NAME || element.propertyName?.text === FLATTEN_CHAT_TREE_NAME,
  );
};

const reportForbiddenCall = (
  issues: Issue[],
  rootDir: string,
  sourceFile: ts.SourceFile,
  filePath: string,
  node: ts.CallExpression,
) => {
  if (ts.isIdentifier(node.expression) && node.expression.text === SAVE_API_NAME) {
    reportIssue(issues, rootDir, sourceFile, filePath, node.expression);
  }
};

const isChatTreeIdentifier = (node: ts.Expression): boolean => ts.isIdentifier(node) && node.text === "chatTree";

const reportFlattenChatTreeSaveBoundaryCall = (
  issues: Issue[],
  rootDir: string,
  sourceFile: ts.SourceFile,
  filePath: string,
  node: ts.CallExpression,
) => {
  const relativeFile = toRepoRelative(rootDir, filePath);
  if (relativeFile !== CHAT_PAGE_STATE_FILE) return;
  if (!ts.isIdentifier(node.expression) || node.expression.text !== FLATTEN_CHAT_TREE_NAME) return;
  const [firstArg] = node.arguments;
  if (firstArg && isChatTreeIdentifier(firstArg)) {
    reportFlattenChatTreeSaveBoundary(issues, rootDir, sourceFile, filePath, node.expression);
  }
};

const typeNodeReferencesImagePart = (node: ts.TypeNode | undefined): boolean => {
  if (!node) return false;
  if (ts.isTypeReferenceNode(node) && ts.isIdentifier(node.typeName) && node.typeName.text === "ImagePart") {
    return true;
  }

  return node.getChildren().some((child) => typeNodeReferencesImagePart(child as ts.TypeNode));
};

const findReturnedFunctionType = (node: ts.VariableDeclaration): ts.TypeNode | undefined => {
  if (node.type) return node.type;
  const initializer = node.initializer;
  if (!initializer) return undefined;
  if ((ts.isArrowFunction(initializer) || ts.isFunctionExpression(initializer)) && initializer.type) {
    return initializer.type;
  }
  if (ts.isCallExpression(initializer)) {
    const [firstArg] = initializer.arguments;
    if (firstArg && (ts.isArrowFunction(firstArg) || ts.isFunctionExpression(firstArg))) {
      return firstArg.type;
    }
  }
  return undefined;
};

const findFunctionBody = (node: ts.VariableDeclaration): ts.ConciseBody | undefined => {
  const initializer = node.initializer;
  if (!initializer) return undefined;
  if (ts.isArrowFunction(initializer) || ts.isFunctionExpression(initializer)) {
    return initializer.body;
  }
  if (ts.isCallExpression(initializer)) {
    const [firstArg] = initializer.arguments;
    if (firstArg && (ts.isArrowFunction(firstArg) || ts.isFunctionExpression(firstArg))) {
      return firstArg.body;
    }
  }
  return undefined;
};

const nodeContainsCall = (node: ts.Node, name: string, firstArgumentName?: string): boolean => {
  let found = false;
  const visit = (current: ts.Node) => {
    if (found) return;
    if (ts.isCallExpression(current) && ts.isIdentifier(current.expression) && current.expression.text === name) {
      const [firstArg] = current.arguments;
      found =
        firstArgumentName === undefined ||
        (firstArg !== undefined && ts.isIdentifier(firstArg) && firstArg.text === firstArgumentName);
      if (found) return;
    }
    ts.forEachChild(current, visit);
  };
  visit(node);
  return found;
};

const isAutoSaveRequestIdCurrent = (node: ts.Node): boolean =>
  ts.isPropertyAccessExpression(node) &&
  node.name.text === "current" &&
  ts.isIdentifier(node.expression) &&
  node.expression.text === "autoSaveRequestIdRef";

const isSaveRequestIdIdentifier = (node: ts.Node): boolean => ts.isIdentifier(node) && node.text === "saveRequestId";

const nodeContainsAutoSaveRequestIdGuard = (node: ts.Node): boolean => {
  let found = false;
  const visit = (current: ts.Node) => {
    if (found) return;
    if (
      ts.isBinaryExpression(current) &&
      (current.operatorToken.kind === ts.SyntaxKind.ExclamationEqualsEqualsToken ||
        current.operatorToken.kind === ts.SyntaxKind.ExclamationEqualsToken)
    ) {
      found =
        (isSaveRequestIdIdentifier(current.left) && isAutoSaveRequestIdCurrent(current.right)) ||
        (isAutoSaveRequestIdCurrent(current.left) && isSaveRequestIdIdentifier(current.right));
      if (found) return;
    }
    ts.forEachChild(current, visit);
  };
  visit(node);
  return found;
};

const reportUiImagePartBoundaryReturn = (
  issues: Issue[],
  rootDir: string,
  sourceFile: ts.SourceFile,
  filePath: string,
  node: ts.Node,
) => {
  const relativeFile = toRepoRelative(rootDir, filePath);
  const boundaryFunctions = UI_IMAGE_PART_BOUNDARY_FUNCTIONS.get(relativeFile);
  if (!boundaryFunctions) return;

  if (ts.isFunctionDeclaration(node) && node.name && boundaryFunctions.has(node.name.text)) {
    if (typeNodeReferencesImagePart(node.type)) {
      reportRequestOnlyImagePartReturn(issues, rootDir, sourceFile, filePath, node.name);
    }
    return;
  }

  if (ts.isVariableDeclaration(node) && ts.isIdentifier(node.name) && boundaryFunctions.has(node.name.text)) {
    if (typeNodeReferencesImagePart(findReturnedFunctionType(node))) {
      reportRequestOnlyImagePartReturn(issues, rootDir, sourceFile, filePath, node.name);
    }
  }
};

const reportAutoSaveGuardrailViolations = (
  issues: Issue[],
  rootDir: string,
  sourceFile: ts.SourceFile,
  filePath: string,
  node: ts.Node,
) => {
  if (toRepoRelative(rootDir, filePath) !== AUTO_SAVE_EFFECT_FILE) return;
  if (!ts.isVariableDeclaration(node) || !ts.isIdentifier(node.name)) return;

  const body = findFunctionBody(node);
  if (!body) return;

  if (node.name.text === "applySaveSuccess" && !nodeContainsCall(body, "isRouteStillEligibleForJob", "job")) {
    reportAutoSaveStaleGuard(
      issues,
      rootDir,
      sourceFile,
      filePath,
      node.name,
      "applySaveSuccess must verify isRouteStillEligibleForJob(job) before applying save results.",
    );
  }

  if (
    (node.name.text === "handleSaveSuccess" || node.name.text === "handleSaveError") &&
    !nodeContainsAutoSaveRequestIdGuard(body)
  ) {
    reportAutoSaveStaleGuard(
      issues,
      rootDir,
      sourceFile,
      filePath,
      node.name,
      `${node.name.text} must compare saveRequestId with autoSaveRequestIdRef.current before applying auto-save results.`,
    );
  }

  if (node.name.text === "executeDirtySaveRetry" && !nodeContainsCall(body, "isCurrentJob", "retryJob")) {
    reportAutoSaveStaleGuard(
      issues,
      rootDir,
      sourceFile,
      filePath,
      node.name,
      "Dirty save retry success must verify isCurrentJob(retryJob) before applying save results.",
    );
  }
};

const checkFile = (rootDir: string, filePath: string): Issue[] => {
  if (isTestFile(filePath) || isAllowedFile(rootDir, filePath)) return [];

  const content = fs.readFileSync(filePath, "utf8");
  const sourceFile = ts.createSourceFile(filePath, content, ts.ScriptTarget.Latest, true);
  const issues: Issue[] = [];
  let importsFlattenChatTree = false;

  const visit = (node: ts.Node) => {
    if (ts.isImportDeclaration(node)) {
      reportForbiddenImport(issues, rootDir, sourceFile, filePath, node);
      importsFlattenChatTree ||= importDeclaresFlattenChatTree(node);
    }
    if (ts.isCallExpression(node)) {
      reportForbiddenCall(issues, rootDir, sourceFile, filePath, node);
      if (importsFlattenChatTree) {
        reportFlattenChatTreeSaveBoundaryCall(issues, rootDir, sourceFile, filePath, node);
      }
    }
    reportUiImagePartBoundaryReturn(issues, rootDir, sourceFile, filePath, node);
    reportAutoSaveGuardrailViolations(issues, rootDir, sourceFile, filePath, node);
    ts.forEachChild(node, visit);
  };

  ts.forEachChild(sourceFile, visit);
  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  const targetDir = path.join(rootDir, "frontend", "src", "features", "chat");
  return collectRepositoryFiles([targetDir], { extensions: [".ts", ".tsx"] }).flatMap((file) =>
    checkFile(rootDir, file),
  );
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "No chat save boundary violations detected.");
}
