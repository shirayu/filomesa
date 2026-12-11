import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

const SDK_MODULE_NAME = "@/types/api/sdk.gen";
const API_CLIENT_MODULE_NAME = "@/lib/api-client";

const issues: Issue[] = [];
let currentRootDir = process.cwd();

const getImportedSdkFunctions = (sourceFile: ts.SourceFile): Set<string> => {
  const imported = new Set<string>();
  for (const statement of sourceFile.statements) {
    if (!ts.isImportDeclaration(statement)) continue;
    const moduleName = (statement.moduleSpecifier as ts.StringLiteral).text;
    if (moduleName !== SDK_MODULE_NAME) continue;
    if (!statement.importClause?.namedBindings) continue;
    if (ts.isNamedImports(statement.importClause.namedBindings)) {
      for (const element of statement.importClause.namedBindings.elements) {
        imported.add(element.name.text);
      }
    }
  }
  return imported;
};

const declaresApiClient = (sourceFile: ts.SourceFile): boolean =>
  sourceFile.statements.some(
    (statement) =>
      ts.isVariableStatement(statement) &&
      statement.declarationList.declarations.some(
        (declaration) => ts.isIdentifier(declaration.name) && declaration.name.text === "apiClient",
      ),
  );

const API_CLIENT_OWNER_PATH = "frontend/src/lib/api-client.ts";

// Only the canonical owner module (lib/api-client) cannot import itself; other same-named declarations are not exempt.
const getApiClientImportStatus = (sourceFile: ts.SourceFile, filePath: string): boolean => {
  const relativePath = path.relative(currentRootDir, filePath).split(path.sep).join("/");
  if (relativePath === API_CLIENT_OWNER_PATH && declaresApiClient(sourceFile)) return true;
  for (const statement of sourceFile.statements) {
    if (!ts.isImportDeclaration(statement)) continue;
    const moduleName = (statement.moduleSpecifier as ts.StringLiteral).text;
    if (moduleName !== API_CLIENT_MODULE_NAME) continue;
    const bindings = statement.importClause?.namedBindings;
    if (bindings && ts.isNamedImports(bindings)) {
      if (bindings.elements.some((el) => el.name.text === "apiClient")) {
        return true;
      }
    }
  }
  return false;
};

const findClientProperty = (node: ts.ObjectLiteralExpression) => {
  return node.properties.find((prop) => {
    if (ts.isPropertyAssignment(prop) || ts.isShorthandPropertyAssignment(prop)) {
      const name = prop.name ? prop.name.getText() : prop.name;
      return name === "client";
    }
    return false;
  });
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

const checkFile = (filePath: string) => {
  const content = fs.readFileSync(filePath, "utf8");
  const sourceFile = ts.createSourceFile(filePath, content, ts.ScriptTarget.Latest, true);
  const sdkFunctions = getImportedSdkFunctions(sourceFile);
  if (!sdkFunctions.size) return;
  const hasApiClient = getApiClientImportStatus(sourceFile, filePath);

  const validateClientValue = (clientProp: ts.PropertyAssignment) => {
    const value = clientProp.initializer;
    if (!ts.isIdentifier(value) || value.text !== "apiClient") {
      reportIssue(sourceFile, value.getStart(), "SDK call must pass apiClient (e.g., client: apiClient)", filePath);
      return;
    }
    if (!hasApiClient) {
      reportIssue(
        sourceFile,
        clientProp.getStart(),
        'apiClient is not imported; add `import { apiClient } from "@/lib/api-client";`',
        filePath,
      );
    }
  };

  const validateObjectArg = (arg: ts.ObjectLiteralExpression) => {
    const clientProp = findClientProperty(arg);
    if (!clientProp) {
      reportIssue(sourceFile, arg.getStart(), 'SDK call missing "client" property; add client: apiClient', filePath);
      return;
    }
    if (ts.isShorthandPropertyAssignment(clientProp)) {
      reportIssue(sourceFile, clientProp.getStart(), 'Use explicit "client: apiClient" instead of shorthand', filePath);
      return;
    }
    if (ts.isPropertyAssignment(clientProp)) {
      validateClientValue(clientProp);
    }
  };

  const handleSdkCall = (call: ts.CallExpression) => {
    const [firstArg] = call.arguments;
    if (!firstArg) {
      reportIssue(
        sourceFile,
        call.getStart(),
        "SDK call missing options object; add { client: apiClient, ... }",
        filePath,
      );
      return;
    }

    if (!ts.isObjectLiteralExpression(firstArg)) {
      reportIssue(
        sourceFile,
        firstArg.getStart(),
        "SDK call uses non-object options; ensure client: apiClient is provided",
        filePath,
      );
      return;
    }

    validateObjectArg(firstArg);
  };

  const visit = (node: ts.Node) => {
    if (ts.isCallExpression(node) && ts.isIdentifier(node.expression) && sdkFunctions.has(node.expression.text)) {
      handleSdkCall(node);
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
  void runCli(runCheck, "No SDK client violations detected.");
}
