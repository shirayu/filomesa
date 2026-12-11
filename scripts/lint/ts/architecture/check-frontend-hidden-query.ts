import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import {
  collectExportedQueryOwnerIndex,
  collectImportedQueryOwnerComponents,
  collectLocalQueryHookNames,
  collectUngatedQueryOwnerComponents,
  normalizeFilePath,
} from "../../../lib/frontend-hidden-query-import-owners";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";
import { has_typescript_directive, has_typescript_exemption } from "../../../packages/test_quality/exemption";

// regex: justified - parses repository source for repository analysis or contract tooling
const TEST_FILE_PATTERN = /\.(?:test|spec|stories)\.tsx?$/;
const OVERLAY_CONTENT_TAGS = new Set(["DialogContent", "SheetContent", "PopoverContent"]);
const EXEMPTION_RULE = "hidden-query-exempt";
const toRepoRelative = (rootDir: string, filePath: string): string =>
  path.relative(rootDir, filePath).replaceAll(path.sep, "/");
const shouldSkip = (filePath: string): boolean => {
  const normalized = filePath.replaceAll("\\", "/");
  return normalized.endsWith(".gen.ts") || normalized.includes("/types/api/") || TEST_FILE_PATTERN.test(normalized);
};
const isQueryHookOwnerFile = (filePath: string): boolean => {
  const normalized = filePath.replaceAll("\\", "/");
  return (
    // regex: justified - parses repository source for repository analysis or contract tooling
    /\/frontend\/src\/hooks\/api\//.test(normalized) || /\/frontend\/src\/features\/media\/hooks\//.test(normalized)
  );
};
const issueAt = (rootDir: string, filePath: string, source: ts.SourceFile, node: ts.Node, message: string): Issue => {
  const { line, character } = source.getLineAndCharacterOfPosition(node.getStart(source));
  return { file: toRepoRelative(rootDir, filePath), line: line + 1, column: character + 1, message };
};

const isUseQueryCallee = (node: ts.CallExpression): boolean => {
  const expression = node.expression;
  return ts.isIdentifier(expression) && ["useQuery", "useInfiniteQuery", "useApiQuery"].includes(expression.text);
};

const nodeContainsQueryCall = (node: ts.Node): boolean => {
  let returnsQuery = false;
  const scan = (child: ts.Node): void => {
    if (ts.isCallExpression(child) && isUseQueryCallee(child)) returnsQuery = true;
    ts.forEachChild(child, scan);
  };
  scan(node);
  return returnsQuery;
};

const collectVariableQueryHookNames = (node: ts.VariableStatement): string[] => {
  if (!node.modifiers?.some((modifier) => modifier.kind === ts.SyntaxKind.ExportKeyword)) return [];
  return node.declarationList.declarations.flatMap((declaration) => {
    // regex: justified - parses repository source for repository analysis or contract tooling
    if (!ts.isIdentifier(declaration.name) || !/^use[A-Z]/.test(declaration.name.text) || !declaration.initializer) {
      return [];
    }
    return nodeContainsQueryCall(declaration.initializer) ? [declaration.name.text] : [];
  });
};

const collectFunctionQueryHookNames = (node: ts.FunctionDeclaration): string[] => {
  // regex: justified - parses repository source for repository analysis or contract tooling
  if (!node.name || !/^use[A-Z]/.test(node.name.text) || !node.body) return [];
  return nodeContainsQueryCall(node.body) ? [node.name.text] : [];
};

const collectQueryHookNames = (files: string[]): Set<string> => {
  const names = new Set<string>();
  for (const filePath of files) {
    if (shouldSkip(filePath) || !isQueryHookOwnerFile(filePath)) continue;
    const source = ts.createSourceFile(filePath, fs.readFileSync(filePath, "utf8"), ts.ScriptTarget.Latest, true);
    const visit = (node: ts.Node): void => {
      if (ts.isVariableStatement(node)) {
        collectVariableQueryHookNames(node).forEach((name) => {
          names.add(name);
        });
      }
      if (ts.isFunctionDeclaration(node)) {
        collectFunctionQueryHookNames(node).forEach((name) => {
          names.add(name);
        });
      }
      ts.forEachChild(node, visit);
    };
    ts.forEachChild(source, visit);
  }
  return names;
};
const malformedExemptionIssues = (rootDir: string, filePath: string, source: ts.SourceFile): Issue[] => {
  const issues: Issue[] = [];
  if (
    has_typescript_directive(source.text, EXEMPTION_RULE) &&
    !has_typescript_exemption(source.text, 0, source.text.length, EXEMPTION_RULE)
  ) {
    const pos = source.text.indexOf(`lint: ${EXEMPTION_RULE}`);
    const { line, character } = source.getLineAndCharacterOfPosition(pos);
    issues.push({
      file: toRepoRelative(rootDir, filePath),
      line: line + 1,
      column: character + 1,
      message: 'Hidden query exemption requires "lint: hidden-query-exempt - <reason>".',
    });
  }
  return issues;
};
const hasReasonedExemption = (source: ts.SourceFile, node: ts.Node): boolean => {
  const { line } = source.getLineAndCharacterOfPosition(node.getStart(source));
  const fromLine = Math.max(0, line - 3);
  const from = source.getPositionOfLineAndCharacter(fromLine, 0);
  return has_typescript_exemption(source.text, from, node.getStart(source), EXEMPTION_RULE);
};
const isOpenStateName = (name: string): boolean => name === "open" || name === "isOpen";

const isOpenStateExpression = (expression: ts.Expression): boolean => {
  if (ts.isIdentifier(expression)) return isOpenStateName(expression.text);
  if (ts.isPropertyAccessExpression(expression)) return isOpenStateName(expression.name.text);
  if (ts.isElementAccessExpression(expression) && ts.isStringLiteral(expression.argumentExpression)) {
    return isOpenStateName(expression.argumentExpression.text);
  }
  if (ts.isParenthesizedExpression(expression)) return isOpenStateExpression(expression.expression);
  if (ts.isBinaryExpression(expression) && expression.operatorToken.kind === ts.SyntaxKind.AmpersandAmpersandToken) {
    return isOpenStateExpression(expression.left) || isOpenStateExpression(expression.right);
  }
  if (
    ts.isCallExpression(expression) &&
    ts.isIdentifier(expression.expression) &&
    expression.expression.text === "Boolean"
  ) {
    return expression.arguments.some((argument) => ts.isExpression(argument) && isOpenStateExpression(argument));
  }
  return false;
};

const hasOpenStateEnabledOption = (node: ts.CallExpression): boolean => {
  const scanExpression = (expression: ts.Expression): boolean => {
    if (ts.isObjectLiteralExpression(expression)) {
      return expression.properties.some((property) => {
        if (!ts.isPropertyAssignment(property)) return false;
        const isEnabledProperty =
          (ts.isIdentifier(property.name) && property.name.text === "enabled") ||
          (ts.isStringLiteral(property.name) && property.name.text === "enabled");
        return isEnabledProperty && isOpenStateExpression(property.initializer);
      });
    }
    return false;
  };
  return node.arguments.some((argument) => ts.isExpression(argument) && scanExpression(argument));
};

const queryOwnerNameForTag = (
  name: ts.JsxTagNameExpression,
  ungatedQueryOwnerComponents: ReadonlySet<string>,
  namespaceQueryOwnerComponents: ReadonlyMap<string, ReadonlySet<string>>,
): string | null => {
  if (ts.isIdentifier(name)) return ungatedQueryOwnerComponents.has(name.text) ? name.text : null;
  if (
    ts.isPropertyAccessExpression(name) &&
    ts.isIdentifier(name.expression) &&
    namespaceQueryOwnerComponents.get(name.expression.text)?.has(name.name.text)
  ) {
    return name.getText();
  }
  return null;
};

const hasOpenStateEnabledAttribute = (node: ts.JsxOpeningElement | ts.JsxSelfClosingElement): boolean =>
  node.attributes.properties.some((property) => {
    if (!ts.isJsxAttribute(property) || !ts.isIdentifier(property.name)) return false;
    if (property.name.text !== "enabled" && !property.name.text.endsWith("Enabled")) return false;
    const initializer = property.initializer;
    return Boolean(
      initializer &&
        ts.isJsxExpression(initializer) &&
        initializer.expression &&
        isOpenStateExpression(initializer.expression),
    );
  });

const functionHasUngatedQuery = (
  source: ts.SourceFile,
  node: ts.FunctionLikeDeclarationBase,
  queryHookNames: ReadonlySet<string>,
): boolean => {
  let found = false;
  const visit = (child: ts.Node): void => {
    if (found) return;
    if (ts.isFunctionLike(child) && child !== node) return;
    if (ts.isCallExpression(child) && ts.isIdentifier(child.expression) && queryHookNames.has(child.expression.text)) {
      found = !hasOpenStateEnabledOption(child) && !hasReasonedExemption(source, child);
      return;
    }
    ts.forEachChild(child, visit);
  };
  ts.forEachChild(node, visit);
  return found;
};

const collectLocalUngatedQueryOwnerComponents = (
  source: ts.SourceFile,
  queryHookNames: ReadonlySet<string>,
): ReadonlySet<string> => collectUngatedQueryOwnerComponents(source, queryHookNames, functionHasUngatedQuery);

const functionHasOverlayContent = (node: ts.Node): boolean => {
  let found = false;
  const visit = (child: ts.Node): void => {
    if (found) return;
    if (
      (ts.isJsxOpeningElement(child) || ts.isJsxSelfClosingElement(child)) &&
      OVERLAY_CONTENT_TAGS.has(child.tagName.getText())
    ) {
      found = true;
      return;
    }
    ts.forEachChild(child, visit);
  };
  ts.forEachChild(node, visit);
  return found;
};

const openStateConditionPolarity = (expression: ts.Expression): boolean | null => {
  if (ts.isParenthesizedExpression(expression)) return openStateConditionPolarity(expression.expression);
  if (
    ts.isPrefixUnaryExpression(expression) &&
    expression.operator === ts.SyntaxKind.ExclamationToken &&
    ts.isExpression(expression.operand)
  ) {
    const operandPolarity = openStateConditionPolarity(expression.operand);
    return operandPolarity === null ? null : !operandPolarity;
  }
  return isOpenStateExpression(expression) ? true : null;
};

const checkFunction = (
  rootDir: string,
  filePath: string,
  source: ts.SourceFile,
  node: ts.FunctionLikeDeclarationBase,
  queryHookNames: ReadonlySet<string>,
  ungatedQueryOwnerComponents: ReadonlySet<string>,
  namespaceQueryOwnerComponents: ReadonlyMap<string, ReadonlySet<string>>,
): Issue[] => {
  if (!functionHasOverlayContent(node)) return [];
  const issues: Issue[] = [];
  const checkQueryOwnerMount = (child: ts.JsxOpeningElement | ts.JsxSelfClosingElement, isOpenGated: boolean): void => {
    const name = queryOwnerNameForTag(child.tagName, ungatedQueryOwnerComponents, namespaceQueryOwnerComponents);
    if (name === null || isOpenGated || hasOpenStateEnabledAttribute(child)) return;
    issues.push(
      issueAt(
        rootDir,
        filePath,
        source,
        child,
        `Query owner component ${name} is mounted inside hidden UI; gate it with open state, pass an open-gated enabled option to its query hook, or add a reasoned hidden-query-exempt comment.`,
      ),
    );
  };
  const scanHiddenJsx = (child: ts.Node, isOpenGated: boolean): void => {
    if (ts.isJsxElement(child)) {
      checkQueryOwnerMount(child.openingElement, isOpenGated);
      child.children.forEach((grandchild) => {
        scanHiddenJsx(grandchild, isOpenGated);
      });
      return;
    }
    if (ts.isJsxFragment(child)) {
      child.children.forEach((grandchild) => {
        scanHiddenJsx(grandchild, isOpenGated);
      });
      return;
    }
    if (ts.isJsxSelfClosingElement(child)) {
      checkQueryOwnerMount(child, isOpenGated);
      return;
    }
    if (ts.isJsxExpression(child) && child.expression) {
      scanHiddenExpression(child.expression, isOpenGated);
    }
  };
  const scanHiddenExpression = (expression: ts.Expression, isOpenGated: boolean): void => {
    if (ts.isParenthesizedExpression(expression)) {
      scanHiddenExpression(expression.expression, isOpenGated);
      return;
    }
    if (ts.isBinaryExpression(expression) && expression.operatorToken.kind === ts.SyntaxKind.AmpersandAmpersandToken) {
      scanHiddenExpression(expression.right, isOpenGated || openStateConditionPolarity(expression.left) === true);
      return;
    }
    if (
      ts.isBinaryExpression(expression) &&
      (expression.operatorToken.kind === ts.SyntaxKind.BarBarToken ||
        expression.operatorToken.kind === ts.SyntaxKind.QuestionQuestionToken)
    ) {
      scanHiddenExpression(expression.left, isOpenGated);
      scanHiddenExpression(expression.right, isOpenGated);
      return;
    }
    if (ts.isConditionalExpression(expression)) {
      const polarity = openStateConditionPolarity(expression.condition);
      scanHiddenExpression(expression.whenTrue, isOpenGated || polarity === true);
      scanHiddenExpression(expression.whenFalse, isOpenGated || polarity === false);
      return;
    }
    scanHiddenJsx(expression, isOpenGated);
  };
  const visit = (child: ts.Node): void => {
    if (ts.isFunctionLike(child) && child !== node) return;
    if (ts.isJsxElement(child) && OVERLAY_CONTENT_TAGS.has(child.openingElement.tagName.getText())) {
      child.children.forEach((grandchild) => {
        scanHiddenJsx(grandchild, false);
      });
    }
    if (ts.isCallExpression(child) && ts.isIdentifier(child.expression) && queryHookNames.has(child.expression.text)) {
      if (!hasOpenStateEnabledOption(child) && !hasReasonedExemption(source, child)) {
        issues.push(
          issueAt(
            rootDir,
            filePath,
            source,
            child,
            `Query hook ${child.expression.text} is inside hidden UI; pass an enabled option tied to open state, conditionally mount the query owner, or add a reasoned hidden-query-exempt comment.`,
          ),
        );
      }
    }
    ts.forEachChild(child, visit);
  };
  ts.forEachChild(node, visit);
  return issues;
};

const checkFile = (
  rootDir: string,
  filePath: string,
  queryHookNames: ReadonlySet<string>,
  fileSet: ReadonlySet<string>,
  exportedQueryOwnerIndex: ReadonlyMap<string, ReadonlySet<string>>,
): Issue[] => {
  if (shouldSkip(filePath) || !filePath.endsWith(".tsx")) return [];
  const source = ts.createSourceFile(filePath, fs.readFileSync(filePath, "utf8"), ts.ScriptTarget.Latest, true);
  const issues = malformedExemptionIssues(rootDir, filePath, source);
  const localQueryHookNames = collectLocalQueryHookNames(source, queryHookNames);
  const ungatedQueryOwnerComponents = new Set(collectLocalUngatedQueryOwnerComponents(source, localQueryHookNames));
  const importedQueryOwnerComponents = collectImportedQueryOwnerComponents(
    rootDir,
    filePath,
    source,
    fileSet,
    exportedQueryOwnerIndex,
  );
  importedQueryOwnerComponents.names.forEach((name) => {
    ungatedQueryOwnerComponents.add(name);
  });
  const visit = (node: ts.Node): void => {
    if (ts.isFunctionDeclaration(node) || ts.isFunctionExpression(node) || ts.isArrowFunction(node)) {
      issues.push(
        ...checkFunction(
          rootDir,
          filePath,
          source,
          node,
          localQueryHookNames,
          ungatedQueryOwnerComponents,
          importedQueryOwnerComponents.namespaces,
        ),
      );
    }
    ts.forEachChild(node, visit);
  };
  ts.forEachChild(source, visit);
  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  const files = collectRepositoryFiles([path.join(rootDir, "frontend", "src")], { extensions: [".ts", ".tsx"] });
  const fileSet = new Set(files.map((filePath) => normalizeFilePath(filePath)));
  const queryHookNames = collectQueryHookNames(files);
  const exportedQueryOwnerIndex = collectExportedQueryOwnerIndex(
    rootDir,
    files,
    queryHookNames,
    shouldSkip,
    collectLocalUngatedQueryOwnerComponents,
    functionHasUngatedQuery,
  );
  return files.flatMap((filePath) => checkFile(rootDir, filePath, queryHookNames, fileSet, exportedQueryOwnerIndex));
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "No hidden UI query violations detected.");
}
