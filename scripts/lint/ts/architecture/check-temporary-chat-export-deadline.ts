import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";

const OWNER_PATH = "frontend/src/features/chat/sessions/temporaryChatExport.ts";
const DEADLINE_NAME = "TEMPORARY_CHAT_EXPORT_DEADLINE_MS";
const SDK_CALL_NAME = "exportTemporaryChatApiSessionsExportTempPost";

type SourceEvidence = {
  hasFiniteDeadline: boolean;
  declaredAbortControllers: Set<string>;
  timerAbortedControllers: Set<string>;
  deadlineControllers: Set<string>;
  deadlineTimerIds: Set<string>;
  cleanedTimerIds: Set<string>;
  sdkCalls: ts.CallExpression[];
};

const findAbortedControllers = (node: ts.Node): Set<string> => {
  const controllers = new Set<string>();
  const visit = (child: ts.Node): void => {
    if (
      ts.isCallExpression(child) &&
      ts.isPropertyAccessExpression(child.expression) &&
      child.expression.name.text === "abort" &&
      ts.isIdentifier(child.expression.expression)
    ) {
      controllers.add(child.expression.expression.text);
    }
    ts.forEachChild(child, visit);
  };
  visit(node);
  return controllers;
};

const isAbortController = (declaration: ts.VariableDeclaration): boolean =>
  declaration.initializer !== undefined &&
  ts.isNewExpression(declaration.initializer) &&
  ts.isIdentifier(declaration.initializer.expression) &&
  declaration.initializer.expression.text === "AbortController";

const isDeadlineTimer = (declaration: ts.VariableDeclaration): boolean => {
  if (
    !ts.isIdentifier(declaration.name) ||
    declaration.initializer === undefined ||
    !ts.isCallExpression(declaration.initializer) ||
    !ts.isIdentifier(declaration.initializer.expression) ||
    declaration.initializer.expression.text !== "setTimeout"
  ) {
    return false;
  }
  const [callback, delay] = declaration.initializer.arguments;
  if (
    callback === undefined ||
    delay === undefined ||
    !ts.isIdentifier(delay) ||
    delay.text !== DEADLINE_NAME ||
    (!ts.isArrowFunction(callback) && !ts.isFunctionExpression(callback))
  ) {
    return false;
  }
  return findAbortedControllers(callback).size > 0;
};

const recordVariableEvidence = (node: ts.Node, evidence: SourceEvidence): void => {
  if (!ts.isVariableDeclaration(node) || !ts.isIdentifier(node.name)) return;
  if (node.name.text === DEADLINE_NAME) {
    evidence.hasFiniteDeadline =
      node.initializer !== undefined && ts.isNumericLiteral(node.initializer) && Number(node.initializer.text) > 0;
  }
  if (isAbortController(node)) evidence.declaredAbortControllers.add(node.name.text);
  if (isDeadlineTimer(node)) {
    for (const controllerName of findAbortedControllers(node.initializer!)) {
      evidence.timerAbortedControllers.add(controllerName);
    }
    evidence.deadlineTimerIds.add(node.name.text);
  }
};

const recordCallEvidence = (node: ts.Node, evidence: SourceEvidence): void => {
  if (!ts.isCallExpression(node) || !ts.isIdentifier(node.expression)) return;
  if (
    node.expression.text === "clearTimeout" &&
    node.arguments[0] !== undefined &&
    ts.isIdentifier(node.arguments[0])
  ) {
    evidence.cleanedTimerIds.add(node.arguments[0].text);
  }
  if (node.expression.text === SDK_CALL_NAME) evidence.sdkCalls.push(node);
};

const recordEvidence = (node: ts.Node, evidence: SourceEvidence): void => {
  recordVariableEvidence(node, evidence);
  recordCallEvidence(node, evidence);
};

const getAbortSignalControllerName = (call: ts.CallExpression, sourceFile: ts.SourceFile): string | null => {
  const options = call.arguments[0];
  if (options === undefined || !ts.isObjectLiteralExpression(options)) return null;
  const signal = options.properties.find(
    (property): property is ts.PropertyAssignment =>
      ts.isPropertyAssignment(property) && property.name.getText(sourceFile) === "signal",
  );
  if (
    signal === undefined ||
    !ts.isPropertyAccessExpression(signal.initializer) ||
    signal.initializer.name.text !== "signal" ||
    !ts.isIdentifier(signal.initializer.expression)
  ) {
    return null;
  }
  return signal.initializer.expression.text;
};

const checkSource = (rootDir: string, source: string): Issue[] => {
  const filePath = path.join(rootDir, OWNER_PATH);
  const sourceFile = ts.createSourceFile(filePath, source, ts.ScriptTarget.Latest, true);
  const issues: Issue[] = [];
  const addIssue = (node: ts.Node, message: string): void => {
    const { line, character } = sourceFile.getLineAndCharacterOfPosition(node.getStart(sourceFile));
    issues.push({ file: OWNER_PATH, line: line + 1, column: character + 1, message });
  };
  const evidence: SourceEvidence = {
    hasFiniteDeadline: false,
    declaredAbortControllers: new Set(),
    timerAbortedControllers: new Set(),
    deadlineControllers: new Set(),
    deadlineTimerIds: new Set(),
    cleanedTimerIds: new Set(),
    sdkCalls: [],
  };

  const visit = (node: ts.Node): void => {
    recordEvidence(node, evidence);
    ts.forEachChild(node, visit);
  };
  visit(sourceFile);
  for (const controllerName of evidence.timerAbortedControllers) {
    if (evidence.declaredAbortControllers.has(controllerName)) {
      evidence.deadlineControllers.add(controllerName);
    }
  }

  if (
    !evidence.hasFiniteDeadline ||
    ![...evidence.deadlineTimerIds].some((timerId) => evidence.cleanedTimerIds.has(timerId))
  ) {
    addIssue(sourceFile, `Temporary chat export must define a positive ${DEADLINE_NAME} and clear its deadline timer.`);
  }
  if (evidence.sdkCalls.length === 0) {
    addIssue(sourceFile, `Temporary chat export must call ${SDK_CALL_NAME} through the deadline owner.`);
  }
  for (const call of evidence.sdkCalls) {
    const controllerName = getAbortSignalControllerName(call, sourceFile);
    if (controllerName === null || !evidence.deadlineControllers.has(controllerName)) {
      addIssue(call, "Temporary chat export SDK call must pass the AbortController controlled by its deadline timer.");
    }
  }
  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  const filePath = path.join(rootDir, OWNER_PATH);
  if (!fs.existsSync(filePath)) {
    return [{ file: OWNER_PATH, message: "Temporary chat export deadline owner file is missing." }];
  }
  return checkSource(rootDir, fs.readFileSync(filePath, "utf8"));
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "Temporary chat export deadline contract is present.");
}
