import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

const CHAT_STATE_FILE = "frontend/src/features/chat/hooks/useChatState.ts";
const STREAM_CHUNK_LOOP_FILE = "frontend/src/features/chat/hooks/useChatStreaming.loop.chunk.ts";
const MESSAGE_EDIT_SAVE_ACTIONS_FILE = "frontend/src/features/chat/messages/hooks/useMessageEditSaveActions.ts";
const toRepoRelative = (rootDir: string, filePath: string): string =>
  // regex: justified - parses repository source for repository analysis or contract tooling
  path.relative(rootDir, filePath).replace(/\\/g, "/");

const isTestFile = (filePath: string): boolean =>
  // regex: justified - parses repository source for repository analysis or contract tooling
  /(^|[\\/])__tests__([\\/])/.test(filePath) || /\.test\.(ts|tsx)$/.test(filePath);

const report = (
  issues: Issue[],
  rootDir: string,
  sourceFile: ts.SourceFile,
  filePath: string,
  node: ts.Node,
  message: string,
) => {
  const { line, character } = sourceFile.getLineAndCharacterOfPosition(node.getStart());
  issues.push({ file: toRepoRelative(rootDir, filePath), line: line + 1, column: character + 1, message });
};

const nodeContainsSelectSaveableMessagesWithStreamBuffers = (node: ts.Node): boolean => {
  let found = false;
  const visit = (current: ts.Node) => {
    if (found) return;
    if (
      ts.isCallExpression(current) &&
      ts.isIdentifier(current.expression) &&
      current.expression.text === "selectSaveableMessages"
    ) {
      const [firstArg, secondArg] = current.arguments;
      found =
        firstArg !== undefined &&
        secondArg !== undefined &&
        ts.isIdentifier(firstArg) &&
        firstArg.text === "chatTree" &&
        ts.isIdentifier(secondArg) &&
        secondArg.text === "streamBuffers";
      if (found) return;
    }
    ts.forEachChild(current, visit);
  };
  visit(node);
  return found;
};

const nodeContainsPropertyAccess = (node: ts.Node, objectName: string, propertyName: string): boolean => {
  let found = false;
  const visit = (current: ts.Node) => {
    if (found) return;
    if (
      ts.isPropertyAccessExpression(current) &&
      current.name.text === propertyName &&
      ts.isIdentifier(current.expression) &&
      current.expression.text === objectName
    ) {
      found = true;
      return;
    }
    ts.forEachChild(current, visit);
  };
  visit(node);
  return found;
};

const checkSaveableSelector = (
  issues: Issue[],
  rootDir: string,
  sourceFile: ts.SourceFile,
  filePath: string,
  node: ts.Node,
) => {
  if (toRepoRelative(rootDir, filePath) !== CHAT_STATE_FILE) return;
  if (!ts.isVariableDeclaration(node) || !ts.isIdentifier(node.name) || node.name.text !== "saveableMessages") return;
  if (node.initializer && !nodeContainsSelectSaveableMessagesWithStreamBuffers(node.initializer)) {
    report(
      issues,
      rootDir,
      sourceFile,
      filePath,
      node.name,
      "Chat saveable messages must use selectSaveableMessages(chatTree, streamBuffers) so in-flight stream buffers are saved.",
    );
  }
};

const checkPersistedCanonicalMetadata = (
  issues: Issue[],
  rootDir: string,
  sourceFile: ts.SourceFile,
  filePath: string,
  node: ts.Node,
) => {
  if (toRepoRelative(rootDir, filePath) !== STREAM_CHUNK_LOOP_FILE) return;
  if (!ts.isFunctionDeclaration(node) || node.name?.text !== "applyProcessedChunk") return;
  if (
    nodeContainsPropertyAccess(node, "result", "persisted_message") &&
    !nodeContainsPropertyAccess(node, "result", "persisted_chat_message")
  ) {
    report(
      issues,
      rootDir,
      sourceFile,
      filePath,
      node.name,
      "Streaming metadata handlers must carry persisted_chat_message alongside persisted_message.",
    );
  }
};

const isUndefinedInitializer = (node: ts.Expression): boolean =>
  node.kind === ts.SyntaxKind.UndefinedKeyword || (ts.isIdentifier(node) && node.text === "undefined");

const checkAssistantEditContinuation = (
  issues: Issue[],
  rootDir: string,
  sourceFile: ts.SourceFile,
  filePath: string,
  node: ts.Node,
) => {
  if (toRepoRelative(rootDir, filePath) !== MESSAGE_EDIT_SAVE_ACTIONS_FILE) return;
  if (!ts.isCallExpression(node) || !ts.isIdentifier(node.expression) || node.expression.text !== "onContinue") return;
  const [firstArg] = node.arguments;
  if (!firstArg || !ts.isObjectLiteralExpression(firstArg)) return;
  const editedContentProperty = firstArg.properties.find(
    (property): property is ts.PropertyAssignment =>
      ts.isPropertyAssignment(property) &&
      ((ts.isIdentifier(property.name) && property.name.text === "editedContent") ||
        (ts.isStringLiteral(property.name) && property.name.text === "editedContent")),
  );
  if (!editedContentProperty || !isUndefinedInitializer(editedContentProperty.initializer)) {
    report(
      issues,
      rootDir,
      sourceFile,
      filePath,
      editedContentProperty?.name ?? node.expression,
      "Assistant edit + Continue must save the edited assistant message first and pass editedContent: undefined.",
    );
  }
};

const checkFile = (rootDir: string, filePath: string): Issue[] => {
  if (isTestFile(filePath)) return [];
  const sourceFile = ts.createSourceFile(filePath, fs.readFileSync(filePath, "utf8"), ts.ScriptTarget.Latest, true);
  const issues: Issue[] = [];
  const visit = (node: ts.Node) => {
    checkSaveableSelector(issues, rootDir, sourceFile, filePath, node);
    checkPersistedCanonicalMetadata(issues, rootDir, sourceFile, filePath, node);
    checkAssistantEditContinuation(issues, rootDir, sourceFile, filePath, node);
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
  void runCli(runCheck, "No chat save boundary extension violations detected.");
}
