import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

const TARGET_DIR = path.join("frontend", "src", "features", "chat");
const TARGET_EXTRA_DIR = path.join("frontend", "src", "pages", "chat");
const CHAT_HISTORY_ACCESSOR = "CHAT_HISTORY";
const CACHE_KEYS_MODULE_NAME = "CACHE_KEYS";
const FORBIDDEN_METHODS = new Set([
  "invalidateQueries",
  "refetchQueries",
  "removeQueries",
  "resetQueries",
  "setQueryData",
  "setQueriesData",
]);
// These pre-date the facade and stay outside the reconciliation trigger boundary on purpose: message
// delete, title update, cross-tab session sync, and post-save canonical cache sync mutate CHAT_HISTORY
// as a side effect of a mutation/event they already own, not as a reconciliation episode.
// This keeps the reconciliation trigger boundary limited to canonical recovery episodes.
const ALLOWED_RELATIVE_FILES = new Set([
  "frontend/src/features/chat/sessions/chatHistoryReconciliationTrigger.ts",
  "frontend/src/features/chat/sessions/useChatCrossTabSessionSync.ts",
  "frontend/src/features/chat/sessions/useChatSessionQueries.ts",
  "frontend/src/features/chat/facade/useChatDeletionHandlers.ts",
  "frontend/src/features/chat/sessions/sessionCacheSync.ts",
]);

// The single production entrypoint allowed to enqueue a reconciliation episode against the facade.
// Every other production caller must route through triggerChatHistoryReconciliation /
// triggerVisibleChatHistoryReconciliation (chatHistoryReconciliationTrigger.ts) instead of importing
// the facade directly, so there is exactly one place production code starts an episode.
const SINGLE_OWNER_ENTRYPOINT_FILE = "frontend/src/features/chat/sessions/runtimeHistoryQueries.ts";
const RECONCILIATION_FACADE_MODULE_FRAGMENT = "runtimeReconciliationFacade";
const FACADE_ENTRYPOINT_EXPORTS = new Set(["enqueueReconciliationTrigger", "runReconciliationTrigger"]);

// The single production owner allowed to invoke the raw runtime-history transport. Any other file
// reaching this accessor is a second, uncoordinated transport owner racing the facade's episode.
const SINGLE_TRANSPORT_OWNER_FILE = "frontend/src/features/chat/sessions/runtimeReconciliationFacade.ts";
const RUNTIME_HISTORY_TRANSPORT_ACCESSOR = "getRuntimeHistory";

// The legacy module was deleted because runtimeReconciliationFacade.ts is the sole scheduler. A
// file under this name reappearing, or anything importing from it, would reintroduce the
// double-scheduler that the current ownership boundary prevents.
const FORBIDDEN_LEGACY_MODULE_FRAGMENTS = ["runtimeHistoryReconciliation"];

// The reconciliation facade's `apply` ack must prove the settled payload actually committed to the
// visible tree (requestRuntimeHistoryApply / the apply-owner registry); a callback that ignores its
// payload parameter and always resolves accepted is the unconditional-ack regression this task fixed.
const APPLY_OPTION_PROPERTY_NAME = "apply";

const toRepoRelative = (rootDir: string, filePath: string): string =>
  // regex: justified - parses repository source for repository analysis or contract tooling
  path.relative(rootDir, filePath).replace(/\\/g, "/");

const isTestFile = (filePath: string): boolean =>
  // regex: justified - parses repository source for repository analysis or contract tooling
  /(^|[\\/])__tests__([\\/])/.test(filePath) || /\.test\.(ts|tsx)$/.test(filePath);

const isAllowedFile = (rootDir: string, filePath: string): boolean =>
  ALLOWED_RELATIVE_FILES.has(toRepoRelative(rootDir, filePath));

const isCacheKeysDestructure = (node: ts.Node): node is ts.VariableDeclaration & { name: ts.ObjectBindingPattern } =>
  ts.isVariableDeclaration(node) &&
  node.initializer !== undefined &&
  ts.isIdentifier(node.initializer) &&
  node.initializer.text === CACHE_KEYS_MODULE_NAME &&
  ts.isObjectBindingPattern(node.name);

const chatHistoryLocalNameOf = (element: ts.BindingElement): string | undefined => {
  if (element.dotDotDotToken) return undefined;
  const propertyName = element.propertyName ?? element.name;
  if (!ts.isIdentifier(propertyName) || propertyName.text !== CHAT_HISTORY_ACCESSOR) return undefined;
  return ts.isIdentifier(element.name) ? element.name.text : undefined;
};

// Tracks local identifiers bound by `const { CHAT_HISTORY } = CACHE_KEYS` (or a renamed binding),
// since those identifiers are then called bare (`chatHistory(sessionId)`) rather than through a
// `CACHE_KEYS.CHAT_HISTORY` property access, which the AST walk below must also recognize.
const collectChatHistoryDestructuredLocalNames = (sourceFile: ts.SourceFile): ReadonlySet<string> => {
  const localNames = new Set<string>();

  const visit = (node: ts.Node) => {
    if (isCacheKeysDestructure(node)) {
      for (const element of node.name.elements) {
        const localName = chatHistoryLocalNameOf(element);
        if (localName) localNames.add(localName);
      }
    }
    ts.forEachChild(node, visit);
  };

  visit(sourceFile);
  return localNames;
};

const referencesChatHistory = (node: ts.Node, destructuredLocalNames: ReadonlySet<string>): boolean => {
  if (ts.isPropertyAccessExpression(node) && ts.isIdentifier(node.name) && node.name.text === CHAT_HISTORY_ACCESSOR) {
    return true;
  }
  if (ts.isIdentifier(node) && destructuredLocalNames.has(node.text)) {
    return true;
  }
  return false;
};

const callArgumentsReferenceChatHistory = (
  node: ts.CallExpression,
  destructuredLocalNames: ReadonlySet<string>,
): boolean =>
  node.arguments.some((argument) => {
    let found = false;
    const visit = (current: ts.Node) => {
      if (found) return;
      if (referencesChatHistory(current, destructuredLocalNames)) {
        found = true;
        return;
      }
      ts.forEachChild(current, visit);
    };
    visit(argument);
    return found;
  });

const reportIssue = (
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

const reportViolation = (
  issues: Issue[],
  rootDir: string,
  sourceFile: ts.SourceFile,
  filePath: string,
  node: ts.Node,
) =>
  reportIssue(
    issues,
    rootDir,
    sourceFile,
    filePath,
    node,
    "Do not call queryClient.invalidateQueries/refetchQueries/removeQueries/resetQueries/setQueryData/" +
      "setQueriesData against CACHE_KEYS.CHAT_HISTORY directly (including via a destructured local " +
      "identifier); route through triggerChatHistoryReconciliation (chatHistoryReconciliationTrigger.ts) " +
      "so the fetch is attributed to a ReconciliationTriggerReason and stays on the facade's episode owner.",
  );

const moduleSpecifierText = (moduleSpecifier: ts.Expression): string | undefined =>
  ts.isStringLiteralLike(moduleSpecifier) ? moduleSpecifier.text : undefined;

/**
 * Flags any import from a module whose specifier contains a forbidden legacy fragment (the deleted
 * double-scheduler module), so a reintroduced file or a stray import of it fails independently of
 * whether it is ever called.
 */
const checkForbiddenLegacyImports = (issues: Issue[], rootDir: string, sourceFile: ts.SourceFile, filePath: string) => {
  const visit = (node: ts.Node) => {
    if (ts.isImportDeclaration(node)) {
      const specifierText = moduleSpecifierText(node.moduleSpecifier);
      if (specifierText && FORBIDDEN_LEGACY_MODULE_FRAGMENTS.some((fragment) => specifierText.includes(fragment))) {
        reportIssue(
          issues,
          rootDir,
          sourceFile,
          filePath,
          node,
          `Import from a forbidden legacy reconciliation module ("${specifierText}"). ` +
            "runtimeReconciliationFacade.ts is the sole scheduler owner; the legacy module was removed " +
            "as part of the single-owner reconciliation design and must not be reintroduced or imported.",
        );
      }
    }
    ts.forEachChild(node, visit);
  };
  visit(sourceFile);
};

const reportEntrypointOnlyImports = (
  issues: Issue[],
  rootDir: string,
  sourceFile: ts.SourceFile,
  filePath: string,
  namedBindings: ts.NamedImports,
) => {
  for (const element of namedBindings.elements) {
    const importedName = (element.propertyName ?? element.name).text;
    if (!FACADE_ENTRYPOINT_EXPORTS.has(importedName)) continue;
    reportIssue(
      issues,
      rootDir,
      sourceFile,
      filePath,
      element,
      `Import "${importedName}" only from ${SINGLE_OWNER_ENTRYPOINT_FILE}: it is the single ` +
        "production owner allowed to start a reconciliation episode against the facade. A second " +
        "caller would create a second coalescing owner racing the same session's episode.",
    );
  }
};

/**
 * Flags any production import of the facade's episode-starting exports outside the single owner
 * entrypoint file, so a second production caller cannot start an independent coalescing episode.
 */
const checkSingleOwnerEntrypoint = (issues: Issue[], rootDir: string, sourceFile: ts.SourceFile, filePath: string) => {
  if (toRepoRelative(rootDir, filePath) === SINGLE_OWNER_ENTRYPOINT_FILE) return;
  const visit = (node: ts.Node) => {
    const namedBindings = ts.isImportDeclaration(node) ? node.importClause?.namedBindings : undefined;
    const specifierText = ts.isImportDeclaration(node) ? moduleSpecifierText(node.moduleSpecifier) : undefined;
    if (
      namedBindings &&
      ts.isNamedImports(namedBindings) &&
      specifierText?.includes(RECONCILIATION_FACADE_MODULE_FRAGMENT)
    ) {
      reportEntrypointOnlyImports(issues, rootDir, sourceFile, filePath, namedBindings);
    }
    ts.forEachChild(node, visit);
  };
  visit(sourceFile);
};

/**
 * Flags any reference to the raw runtime-history transport accessor outside the single transport
 * owner file, so a second file cannot fetch runtime history directly instead of going through the
 * facade's coalesced episode.
 */
const checkSingleTransportOwner = (issues: Issue[], rootDir: string, sourceFile: ts.SourceFile, filePath: string) => {
  if (toRepoRelative(rootDir, filePath) === SINGLE_TRANSPORT_OWNER_FILE) return;
  const visit = (node: ts.Node) => {
    if (
      ts.isPropertyAccessExpression(node) &&
      ts.isIdentifier(node.name) &&
      node.name.text === RUNTIME_HISTORY_TRANSPORT_ACCESSOR
    ) {
      reportIssue(
        issues,
        rootDir,
        sourceFile,
        filePath,
        node.name,
        `Do not reference chatSessionService.${RUNTIME_HISTORY_TRANSPORT_ACCESSOR} outside ` +
          `${SINGLE_TRANSPORT_OWNER_FILE}: it is the single production transport owner for a session's ` +
          "runtime history. A second caller would start an uncoordinated second transport for the same session.",
      );
    }
    ts.forEachChild(node, visit);
  };
  visit(sourceFile);
};

const isBooleanLiteralTrue = (node: ts.Expression): boolean => node.kind === ts.SyntaxKind.TrueKeyword;

const unwrapParentheses = (node: ts.Expression): ts.Expression =>
  ts.isParenthesizedExpression(node) ? unwrapParentheses(node.expression) : node;

/** True for an object literal shaped exactly like `{ accepted: true }` (the unconditional-ack literal). */
const isUnconditionalAckObjectLiteral = (node: ts.Expression): boolean => {
  const unwrapped = unwrapParentheses(node);
  if (!ts.isObjectLiteralExpression(unwrapped) || unwrapped.properties.length !== 1) return false;
  const [property] = unwrapped.properties;
  return (
    ts.isPropertyAssignment(property) &&
    ts.isIdentifier(property.name) &&
    property.name.text === "accepted" &&
    isBooleanLiteralTrue(property.initializer)
  );
};

/** The callback's declared parameters, ignoring a parameter typed/named to be structurally unused. */
const callbackReferencesItsParameter = (fn: ts.ArrowFunction | ts.FunctionExpression): boolean => {
  const [firstParameter] = fn.parameters;
  if (!firstParameter || !ts.isIdentifier(firstParameter.name)) return fn.parameters.length > 0;
  const parameterName = firstParameter.name.text;
  let referenced = false;
  const visit = (node: ts.Node) => {
    if (referenced) return;
    if (ts.isIdentifier(node) && node.text === parameterName && node !== firstParameter.name) {
      referenced = true;
      return;
    }
    ts.forEachChild(node, visit);
  };
  if (ts.isArrowFunction(fn) && !ts.isBlock(fn.body)) {
    visit(fn.body);
  } else if (fn.body) {
    visit(fn.body);
  }
  return referenced;
};

/**
 * Flags an `apply` callback (the reconciliation facade's accepted-apply ack) that returns the
 * unconditional-ack literal `{ accepted: true }` without ever reading its settled-payload
 * parameter. Such a callback cannot possibly be proving the payload committed to the visible tree;
 * it can only be a query-level unconditional ack, which would bypass the visible-commit proof.
 */
const checkNoUnconditionalApplyAck = (
  issues: Issue[],
  rootDir: string,
  sourceFile: ts.SourceFile,
  filePath: string,
) => {
  const visit = (node: ts.Node) => {
    if (ts.isPropertyAssignment(node) && ts.isIdentifier(node.name) && node.name.text === APPLY_OPTION_PROPERTY_NAME) {
      const initializer = node.initializer;
      const isArrowOrFunction = ts.isArrowFunction(initializer) || ts.isFunctionExpression(initializer);
      if (isArrowOrFunction) {
        const returnsUnconditionalAck =
          !ts.isBlock(initializer.body) && isUnconditionalAckObjectLiteral(initializer.body);
        if (returnsUnconditionalAck && !callbackReferencesItsParameter(initializer)) {
          reportIssue(
            issues,
            rootDir,
            sourceFile,
            filePath,
            node,
            `An "${APPLY_OPTION_PROPERTY_NAME}" callback that returns the unconditional-ack literal ` +
              '"{ accepted: true }" without reading its settled-payload parameter never proves the ' +
              "payload committed to the visible tree. Route the ack through the apply-owner registry " +
              "(runtimeHistoryApplyOwner.ts) instead.",
          );
        }
      }
    }
    ts.forEachChild(node, visit);
  };
  visit(sourceFile);
};

const checkFile = (rootDir: string, filePath: string): Issue[] => {
  const content = fs.readFileSync(filePath, "utf8");
  const sourceFile = ts.createSourceFile(filePath, content, ts.ScriptTarget.Latest, true);
  const issues: Issue[] = [];

  if (!isTestFile(filePath)) {
    checkForbiddenLegacyImports(issues, rootDir, sourceFile, filePath);
    checkSingleOwnerEntrypoint(issues, rootDir, sourceFile, filePath);
    checkSingleTransportOwner(issues, rootDir, sourceFile, filePath);
    checkNoUnconditionalApplyAck(issues, rootDir, sourceFile, filePath);
  }

  if (isTestFile(filePath) || isAllowedFile(rootDir, filePath)) return issues;

  const destructuredLocalNames = collectChatHistoryDestructuredLocalNames(sourceFile);
  const visit = (node: ts.Node) => {
    if (
      ts.isCallExpression(node) &&
      ts.isPropertyAccessExpression(node.expression) &&
      ts.isIdentifier(node.expression.name) &&
      FORBIDDEN_METHODS.has(node.expression.name.text) &&
      callArgumentsReferenceChatHistory(node, destructuredLocalNames)
    ) {
      reportViolation(issues, rootDir, sourceFile, filePath, node.expression.name);
    }
    ts.forEachChild(node, visit);
  };
  ts.forEachChild(sourceFile, visit);

  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  const targetDirs = [path.join(rootDir, TARGET_DIR), path.join(rootDir, TARGET_EXTRA_DIR)];
  return collectRepositoryFiles(targetDirs, { extensions: [".ts", ".tsx"] }).flatMap((file) =>
    checkFile(rootDir, file),
  );
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "No direct CHAT_HISTORY cache mutation outside the reconciliation trigger boundary detected.");
}
