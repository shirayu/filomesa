import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../lib/lint-runner";
import { collectRepositoryFiles } from "../../lib/repository-files";

const SOURCE_EXTENSIONS = [".cts", ".mts", ".ts", ".tsx"] as const;
const TEST_MODULE_PATTERN =
  // regex: justified - parses repository source for repository analysis or contract tooling
  /(?:^|\/)(?:__tests__|test|test-utils|test-helpers)(?:\/|$)|(?:\.test(?:-[A-Za-z0-9_-]+)?|\.spec(?:-[A-Za-z0-9_-]+)?|\.testUtils|\.fixtures)(?:\.|\/)/;

const normalize = (value: string): string => value.replaceAll("\\", "/");

const relativePath = (rootDir: string, filePath: string): string => normalize(path.relative(rootDir, filePath));

const isTestPath = (filePath: string): boolean => TEST_MODULE_PATTERN.test(normalize(filePath));

const isTestSpecifier = (specifier: string): boolean => TEST_MODULE_PATTERN.test(specifier);

const issueAt = (rootDir: string, filePath: string, source: ts.SourceFile, node: ts.Node, specifier: string): Issue => {
  const position = source.getLineAndCharacterOfPosition(node.getStart(source));
  return {
    file: relativePath(rootDir, filePath),
    line: position.line + 1,
    column: position.character + 1,
    message: `Production frontend code must not import test-only module "${specifier}"; move shared code to production source or keep the import in test code.`,
  };
};

const compilerOptions = (rootDir: string): ts.CompilerOptions => {
  const config = ts.readConfigFile(path.join(rootDir, "tsconfig.json"), ts.sys.readFile);
  if (config.error) return { baseUrl: rootDir, moduleResolution: ts.ModuleResolutionKind.NodeNext };
  return ts.parseJsonConfigFileContent(config.config, ts.sys, rootDir).options;
};

const candidatePaths = (filePath: string): string[] => [
  filePath,
  ...SOURCE_EXTENSIONS.map((extension) => `${filePath}${extension}`),
  ...SOURCE_EXTENSIONS.map((extension) => path.join(filePath, `index${extension}`)),
];

const resolveModulePath = (
  rootDir: string,
  containingFile: string,
  specifier: string,
  options: ts.CompilerOptions,
): string | null => {
  const resolved = ts.resolveModuleName(specifier, containingFile, options, ts.sys).resolvedModule?.resolvedFileName;
  if (resolved) return resolved;

  const aliasPath = specifier.startsWith("@/")
    ? path.join(rootDir, "frontend", "src", specifier.slice(2))
    : specifier.startsWith(".")
      ? path.resolve(path.dirname(containingFile), specifier)
      : null;
  return aliasPath ? (candidatePaths(aliasPath).find((candidate) => fs.existsSync(candidate)) ?? null) : null;
};

const moduleSpecifierNodes = (source: ts.SourceFile): Array<{ node: ts.Node; specifier: string }> => {
  const modules: Array<{ node: ts.Node; specifier: string }> = [];
  const visit = (node: ts.Node): void => {
    if (
      (ts.isImportDeclaration(node) || ts.isExportDeclaration(node)) &&
      node.moduleSpecifier &&
      ts.isStringLiteralLike(node.moduleSpecifier)
    ) {
      modules.push({ node: node.moduleSpecifier, specifier: node.moduleSpecifier.text });
    }
    if (
      ts.isImportEqualsDeclaration(node) &&
      ts.isExternalModuleReference(node.moduleReference) &&
      node.moduleReference.expression &&
      ts.isStringLiteralLike(node.moduleReference.expression)
    ) {
      modules.push({ node: node.moduleReference.expression, specifier: node.moduleReference.expression.text });
    }
    if (ts.isCallExpression(node)) {
      const isDynamicImport = node.expression.kind === ts.SyntaxKind.ImportKeyword;
      const isRequire = ts.isIdentifier(node.expression) && node.expression.text === "require";
      const argument = node.arguments[0];
      if ((isDynamicImport || isRequire) && argument && ts.isStringLiteralLike(argument)) {
        modules.push({ node: argument, specifier: argument.text });
      }
    }
    ts.forEachChild(node, visit);
  };
  visit(source);
  return modules;
};

const checkSourceFile = (rootDir: string, filePath: string, options: ts.CompilerOptions): Issue[] => {
  const source = ts.createSourceFile(filePath, fs.readFileSync(filePath, "utf8"), ts.ScriptTarget.Latest, true);
  return moduleSpecifierNodes(source)
    .filter(({ specifier }) => {
      if (isTestSpecifier(specifier)) return true;
      const resolved = resolveModulePath(rootDir, filePath, specifier, options);
      return resolved !== null && isTestPath(relativePath(rootDir, resolved));
    })
    .map(({ node, specifier }) => issueAt(rootDir, filePath, source, node, specifier));
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  const sourceRoot = path.join(rootDir, "frontend", "src");
  const options = compilerOptions(rootDir);
  return collectRepositoryFiles([sourceRoot], { extensions: SOURCE_EXTENSIONS })
    .filter((filePath) => !isTestPath(relativePath(rootDir, filePath)))
    .flatMap((filePath) => checkSourceFile(rootDir, filePath, options));
};
