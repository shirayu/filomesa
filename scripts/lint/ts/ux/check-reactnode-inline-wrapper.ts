import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

// regex: justified - parses repository source for repository analysis or contract tooling
const TEST_FILE_PATTERN = /\.(?:test|spec|stories)\.tsx?$/;
const SLOT_PROP_NAMES = new Set(["value", "content", "description", "label", "title", "summary"]);
const INLINE_RESTRICTED_TAGS = new Set(["span", "p", "button", "label"]);

const toRepoRelative = (rootDir: string, filePath: string): string =>
  path.relative(rootDir, filePath).replaceAll(path.sep, "/");

const shouldSkip = (rootDir: string, filePath: string): boolean => {
  const relativePath = toRepoRelative(rootDir, filePath);
  return relativePath.startsWith("frontend/src/types/") || TEST_FILE_PATTERN.test(relativePath);
};

const issueAt = (rootDir: string, filePath: string, source: ts.SourceFile, node: ts.Node): Issue => {
  const { line, character } = source.getLineAndCharacterOfPosition(node.getStart(source));
  return {
    file: toRepoRelative(rootDir, filePath),
    line: line + 1,
    column: character + 1,
    message:
      "ReactNode slot prop is rendered inside an inline-restricted HTML tag. Use an inline-safe type, an inline-safe wrapper, or a block wrapper.",
  };
};

const propertyNameText = (name: ts.PropertyName): string | null => {
  if (ts.isIdentifier(name) || ts.isStringLiteral(name) || ts.isNumericLiteral(name)) return name.text;
  return null;
};

const typeIncludesReactNode = (node: ts.TypeNode | undefined): boolean =>
  // regex: justified - parses repository source for repository analysis or contract tooling
  Boolean(node && /\b(?:React\.)?ReactNode\b/.test(node.getText()));

const addTypeProp = (types: Map<string, Set<string>>, typeName: string, propName: string): void => {
  if (!SLOT_PROP_NAMES.has(propName)) return;
  const props = types.get(typeName) ?? new Set<string>();
  props.add(propName);
  types.set(typeName, props);
};

const collectReactNodeMemberProps = (
  members: ts.NodeArray<ts.TypeElement>,
  typeName: string,
  types: Map<string, Set<string>>,
): void => {
  for (const member of members) {
    if (!ts.isPropertySignature(member) || !member.type) continue;
    const propName = propertyNameText(member.name);
    if (propName && typeIncludesReactNode(member.type)) addTypeProp(types, typeName, propName);
  }
};

const collectReactNodeSlotProps = (source: ts.SourceFile): Map<string, Set<string>> => {
  const result = new Map<string, Set<string>>();

  for (const statement of source.statements) {
    if (ts.isInterfaceDeclaration(statement))
      collectReactNodeMemberProps(statement.members, statement.name.text, result);
    if (ts.isTypeAliasDeclaration(statement) && ts.isTypeLiteralNode(statement.type)) {
      collectReactNodeMemberProps(statement.type.members, statement.name.text, result);
    }
  }

  return result;
};

const typeReferenceName = (node: ts.TypeNode | undefined): string | null => {
  if (!node) return null;
  if (ts.isTypeReferenceNode(node) && ts.isIdentifier(node.typeName)) return node.typeName.text;
  return null;
};

const collectUnsafeLocalNames = (
  parameter: ts.ParameterDeclaration,
  reactNodeSlotProps: ReadonlyMap<string, ReadonlySet<string>>,
): Set<string> => {
  const result = new Set<string>();
  const typeName = typeReferenceName(parameter.type);
  const unsafeProps = typeName ? reactNodeSlotProps.get(typeName) : undefined;
  if (!unsafeProps || !ts.isObjectBindingPattern(parameter.name)) return result;

  for (const element of parameter.name.elements) {
    if (!ts.isIdentifier(element.name)) continue;
    const propName =
      element.propertyName && ts.isIdentifier(element.propertyName) ? element.propertyName.text : element.name.text;
    if (unsafeProps.has(propName)) result.add(element.name.text);
  }
  return result;
};

const isInlineRestrictedElement = (node: ts.JsxElement): boolean =>
  ts.isIdentifier(node.openingElement.tagName) && INLINE_RESTRICTED_TAGS.has(node.openingElement.tagName.text);

const checkFunctionBody = (
  rootDir: string,
  filePath: string,
  source: ts.SourceFile,
  body: ts.ConciseBody | ts.Block | undefined,
  unsafeLocalNames: ReadonlySet<string>,
): Issue[] => {
  if (!body || unsafeLocalNames.size === 0) return [];
  const issues: Issue[] = [];

  const visit = (node: ts.Node): void => {
    if (ts.isJsxElement(node) && isInlineRestrictedElement(node)) {
      for (const child of node.children) {
        if (
          ts.isJsxExpression(child) &&
          child.expression &&
          ts.isIdentifier(child.expression) &&
          unsafeLocalNames.has(child.expression.text)
        ) {
          issues.push(issueAt(rootDir, filePath, source, child.expression));
        }
      }
    }
    ts.forEachChild(node, visit);
  };

  visit(body);
  return issues;
};

const checkFile = (rootDir: string, filePath: string): Issue[] => {
  if (shouldSkip(rootDir, filePath)) return [];
  const source = ts.createSourceFile(
    filePath,
    fs.readFileSync(filePath, "utf8"),
    ts.ScriptTarget.Latest,
    true,
    ts.ScriptKind.TSX,
  );
  const reactNodeSlotProps = collectReactNodeSlotProps(source);
  const issues: Issue[] = [];

  const checkFunction = (
    parameters: ts.NodeArray<ts.ParameterDeclaration>,
    body: ts.ConciseBody | ts.Block | undefined,
  ) => {
    const unsafeLocalNames = parameters.reduce((names, parameter) => {
      collectUnsafeLocalNames(parameter, reactNodeSlotProps).forEach((name) => {
        names.add(name);
      });
      return names;
    }, new Set<string>());
    issues.push(...checkFunctionBody(rootDir, filePath, source, body, unsafeLocalNames));
  };

  const visit = (node: ts.Node): void => {
    if (ts.isFunctionDeclaration(node)) checkFunction(node.parameters, node.body);
    if (ts.isVariableDeclaration(node) && node.initializer && ts.isArrowFunction(node.initializer)) {
      checkFunction(node.initializer.parameters, node.initializer.body);
    }
    ts.forEachChild(node, visit);
  };

  ts.forEachChild(source, visit);
  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  const sourceRoot = path.join(rootDir, "frontend", "src");
  return collectRepositoryFiles([sourceRoot], { extensions: [".tsx"] }).flatMap((filePath) =>
    checkFile(rootDir, filePath),
  );
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "No unsafe ReactNode inline wrappers detected.");
}
