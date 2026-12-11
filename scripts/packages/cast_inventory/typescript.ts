import { createHash } from "node:crypto";
import path from "node:path";
import ts from "@typescript/typescript6";
import { collectRepositoryFiles } from "../../lib/repository-files";
import type { InventoryDisposition, TypeScriptCategory, TypeScriptSite, TypeScriptTargetResolution } from "./models";

const SOURCE_EXTENSIONS = new Set([".cts", ".mts", ".ts", ".tsx"]);
const GENERATED_PATH_PARTS = ["/types/api/", "/types/workflow/", ".gen.ts", ".gen.tsx"];
// regex: justified - parses repository source for repository analysis or contract tooling
const TEST_PATH_PATTERN = /(?:\.test\.|\.spec\.|\/test\/|\/__tests__\/)/;
// regex: justified - parses repository source for repository analysis or contract tooling
const TEST_SUPPORT_PATH_PATTERN = /(?:\.testUtils\.|\.fixtures\.|\/test-utils\/)/;

export const TYPESCRIPT_ROOTS = ["frontend/src", "scripts"] as const;

const isTestPath = (file: string): boolean => TEST_PATH_PATTERN.test(file);

export const normalize = (value: string): string => value.replaceAll("\\", "/");

const hash = (value: string): string => createHash("sha256").update(value).digest("hex").slice(0, 16);

const compilerOptions = (root: string): ts.CompilerOptions => {
  const configPath = path.join(root, "tsconfig.json");
  const config = ts.readConfigFile(configPath, ts.sys.readFile);
  if (config.error) return { jsx: ts.JsxEmit.ReactJSX, skipLibCheck: true, strict: true };
  return ts.parseJsonConfigFileContent(config.config, ts.sys, root).options;
};

export type TypeScriptProgramScan = Readonly<{
  fileNames: readonly string[];
  program: ts.Program;
  checker: ts.TypeChecker;
  root: string;
}>;

export const createTypeScriptProgramScan = (
  root: string,
  roots: readonly string[] = TYPESCRIPT_ROOTS,
): TypeScriptProgramScan => {
  const fileNames = collectRepositoryFiles(
    roots.map((directory) => path.join(root, directory)),
    { extensions: [...SOURCE_EXTENSIONS] },
  );
  const program = ts.createProgram(fileNames, compilerOptions(root));
  return { checker: program.getTypeChecker(), fileNames, program, root };
};

const typeName = (checker: ts.TypeChecker, type: ts.Type | undefined): string | null =>
  type === undefined ? null : checker.typeToString(type, undefined, ts.TypeFormatFlags.NoTruncation);

const INTRINSIC_TARGET_KINDS = new Set<ts.SyntaxKind>([
  ts.SyntaxKind.AnyKeyword,
  ts.SyntaxKind.BigIntKeyword,
  ts.SyntaxKind.BooleanKeyword,
  ts.SyntaxKind.NeverKeyword,
  ts.SyntaxKind.NullKeyword,
  ts.SyntaxKind.NumberKeyword,
  ts.SyntaxKind.ObjectKeyword,
  ts.SyntaxKind.StringKeyword,
  ts.SyntaxKind.SymbolKeyword,
  ts.SyntaxKind.UndefinedKeyword,
  ts.SyntaxKind.UnknownKeyword,
  ts.SyntaxKind.VoidKeyword,
]);

const targetResolutionFor = (
  node: ts.AsExpression | ts.TypeAssertion,
  diagnostics: readonly ts.Diagnostic[],
): TypeScriptTargetResolution => {
  const start = node.type.getStart(node.getSourceFile());
  const end = node.type.end;
  if (
    diagnostics.some((diagnostic) => {
      if (diagnostic.start === undefined) return false;
      const diagnosticEnd = diagnostic.start + (diagnostic.length ?? 0);
      return diagnostic.start < end && diagnosticEnd > start;
    })
  )
    return "unresolved";
  if (
    // regex: justified - parses repository source for repository analysis or contract tooling
    node.type.getText(node.getSourceFile()).replace(/\s+/g, " ").trim() === "const" ||
    INTRINSIC_TARGET_KINDS.has(node.type.kind) ||
    ts.isLiteralTypeNode(node.type)
  )
    return "intrinsic";
  return "resolved";
};

const contextualTypeAt = (
  checker: ts.TypeChecker,
  child: ts.Node,
  parent: ts.Node,
  assertionTarget: string,
): ts.Type | undefined => {
  const direct = ts.isExpression(child) ? checker.getContextualType(child) : undefined;
  if (direct && typeName(checker, direct) !== assertionTarget) return direct;
  if (ts.isVariableDeclaration(parent) && child === parent.initializer && parent.type)
    return checker.getTypeFromTypeNode(parent.type);
  if (ts.isCallExpression(parent) && ts.isExpression(child)) {
    const index = parent.arguments.indexOf(child);
    const parameter = index < 0 ? undefined : checker.getResolvedSignature(parent)?.getParameters()[index];
    if (parameter) return checker.getTypeOfSymbolAtLocation(parameter, parent);
  }
  if (
    ts.isBinaryExpression(parent) &&
    child === parent.right &&
    parent.operatorToken.kind === ts.SyntaxKind.EqualsToken
  )
    return checker.getTypeAtLocation(parent.left);
  return undefined;
};

const contextualTypeFor = (checker: ts.TypeChecker, node: ts.AsExpression | ts.TypeAssertion): ts.Type | undefined => {
  // regex: justified - parses repository source for repository analysis or contract tooling
  const assertionTarget = node.type.getText(node.getSourceFile()).replace(/\s+/g, " ").trim();
  let child: ts.Node = node;
  for (let parent = node.parent; parent && !ts.isSourceFile(parent); child = parent, parent = parent.parent) {
    const contextual = contextualTypeAt(checker, child, parent, assertionTarget);
    if (contextual) return contextual;
  }
  return undefined;
};

const contextualProvenance = (type: ts.Type | undefined): string | null => (type ? declarationProvenance(type) : null);

const hasSemanticDeclaration = (checker: ts.TypeChecker, type: ts.Type | undefined): boolean => {
  if (!type) return false;
  const declarations = [
    ...(type.aliasSymbol?.declarations ?? []),
    ...(type.getSymbol()?.declarations ?? []),
    ...checker.getPropertiesOfType(type).flatMap((property) => property.declarations ?? []),
  ];
  return declarations.some((declaration) =>
    normalize(declaration.getSourceFile().fileName).endsWith("frontend/src/types/semantic-types.gen.ts"),
  );
};

const declarationProvenance = (type: ts.Type): string => {
  const symbol = type.aliasSymbol ?? type.getSymbol();
  const declaration = symbol?.declarations?.[0];
  if (!declaration) return "unresolved-declaration";
  return normalize(declaration.getSourceFile().fileName);
};

const enclosingDeclaration = (node: ts.Node): string => {
  let current: ts.Node | undefined = node.parent;
  while (current) {
    if (
      (ts.isFunctionDeclaration(current) || ts.isClassDeclaration(current) || ts.isMethodDeclaration(current)) &&
      current.name !== undefined
    ) {
      return current.name.getText();
    }
    if (ts.isVariableDeclaration(current)) return current.name.getText();
    current = current.parent;
  }
  return "<module>";
};

const calleeEvidence = (checker: ts.TypeChecker, node: ts.AsExpression | ts.TypeAssertion): string => {
  if (!ts.isCallExpression(node.parent)) return "not-call-argument";
  const index = node.parent.arguments.indexOf(node);
  if (index < 0) return "not-call-argument";
  const callee = node.parent.expression;
  const name = ts.isPropertyAccessExpression(callee) ? callee.name : callee;
  return checker.getSymbolAtLocation(name)?.getName() ?? "unresolved-callee-symbol";
};

const isOtherTestContractSite = (category: TypeScriptCategory, file: string, target: string): boolean =>
  isTestPath(file) &&
  !file.includes("/features/chat/") &&
  (category === "semantic_test_brand" ||
    (category === "test_mock_bypass" && (target === "any" || target === "Mock")) ||
    (category === "test_assertion" &&
      (target === "React.MouseEvent" || target === "React.ChangeEvent<HTMLInputElement>")));

const ownerFor = (category: TypeScriptCategory, file: string, target: string): string => {
  if (isOtherTestContractSite(category, file, target)) return "TS-OTHER-TEST-NON-CHAT";
  if (category === "semantic_test_brand") return file.includes("/features/chat/") ? "TS-CHAT-SEM" : "TS-OTHER-TEST";
  if (category === "test_mock_bypass" || category === "test_assertion") return "TS-OTHER-TEST";
  if (category === "production_narrowing") {
    if (file.startsWith("scripts/")) return "TS-PROD-TOOLING";
    if (TEST_SUPPORT_PATH_PATTERN.test(file)) return "TS-PROD-TEST-SUPPORT";
    if (file.startsWith("frontend/src/features/chat/")) return "TS-PROD-CHAT-RUNTIME";
    return "TS-PROD-FRONTEND";
  }
  return "CAST-INVENTORY";
};

const dispositionFor = (category: TypeScriptCategory): InventoryDisposition =>
  ["semantic_test_brand", "test_mock_bypass", "test_assertion", "production_narrowing"].includes(category)
    ? "forbidden"
    : "allowed";

const classifyTestNever = (
  node: ts.AsExpression | ts.TypeAssertion,
  contextualTypeProvenance: string | null,
  hasSemanticContext: boolean,
  expressionIsUnknown: boolean,
): TypeScriptCategory => {
  if (hasSemanticContext || contextualTypeProvenance?.endsWith("frontend/src/types/semantic-types.gen.ts"))
    return "semantic_test_brand";
  if (ts.isObjectLiteralExpression(node.expression) || ts.isArrayLiteralExpression(node.expression))
    return "test_mock_bypass";
  if (
    ts.isStringLiteral(node.expression) &&
    // regex: justified - parses repository source for repository analysis or contract tooling
    /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(node.expression.text)
  )
    return "semantic_test_brand";
  if (ts.isStringLiteral(node.expression) || node.expression.kind === ts.SyntaxKind.NullKeyword)
    return "test_assertion";
  return expressionIsUnknown ? "unresolved" : "test_assertion";
};

const classify = (
  file: string,
  node: ts.AsExpression | ts.TypeAssertion,
  target: string,
  provenance: string,
  contextualTypeProvenance: string | null,
  hasSemanticContext: boolean,
  expressionIsUnknown: boolean,
): TypeScriptCategory => {
  if (target === "const") return "as_const";
  if (GENERATED_PATH_PARTS.some((part) => file.includes(part))) return "generated";
  if (file.endsWith("semantic-types.gen.ts")) return "trusted_brand_boundary";
  if (
    file.startsWith("scripts/") &&
    // regex: justified - parses repository source for repository analysis or contract tooling
    /\bts\.(?:is[A-Z]|SyntaxKind\b|factory\b|TypeChecker\b)/.test(node.getSourceFile().text)
  ) {
    return "compiler_api";
  }
  if (isTestPath(file) && (target === "any" || target.includes("Mock"))) return "test_mock_bypass";
  if (isTestPath(file) && target === "never")
    return classifyTestNever(node, contextualTypeProvenance, hasSemanticContext, expressionIsUnknown);
  if (isTestPath(file)) return "test_assertion";
  // regex: justified - parses repository source for repository analysis or contract tooling
  if (/\b(?:Event|Navigator|Window|Document|MessageEvent)\b/.test(target) || provenance.includes("node_modules")) {
    return "external_boundary";
  }
  return "production_narrowing";
};

export const extractTypeScriptSitesFromScan = (scan: TypeScriptProgramScan): TypeScriptSite[] => {
  const { checker, fileNames, program, root } = scan;
  const rows: TypeScriptSite[] = [];

  for (const sourceFile of program.getSourceFiles()) {
    const absolute = path.resolve(sourceFile.fileName);
    if (!fileNames.some((file) => path.resolve(file) === absolute)) continue;
    const relativePath = normalize(path.relative(root, absolute));
    const diagnostics = program.getSemanticDiagnostics(sourceFile);
    const ordinals = new Map<string, number>();
    const visit = (node: ts.Node): void => {
      if (ts.isAsExpression(node) || ts.isTypeAssertionExpression(node)) {
        // regex: justified - parses repository source for repository analysis or contract tooling
        const target = node.type.getText(sourceFile).replace(/\s+/g, " ").trim();
        const targetResolution = targetResolutionFor(node, diagnostics);
        const contextualType = contextualTypeFor(checker, node);
        const contextual = typeName(checker, contextualType);
        const contextualTypeProvenance = contextualProvenance(contextualType);
        const targetType = checker.getTypeFromTypeNode(node.type);
        const provenance = `${declarationProvenance(targetType)};callee=${calleeEvidence(checker, node)}`;
        // regex: justified - parses repository source for repository analysis or contract tooling
        const fingerprint = hash(`${node.kind}|${node.getText(sourceFile).replace(/\s+/g, " ")}`);
        const enclosing = enclosingDeclaration(node);
        const ordinalKey = `${enclosing}|${fingerprint}`;
        const ordinal = ordinals.get(ordinalKey) ?? 0;
        ordinals.set(ordinalKey, ordinal + 1);
        const expressionIsUnknown = Boolean(checker.getTypeAtLocation(node.expression).flags & ts.TypeFlags.Unknown);
        const category =
          targetResolution === "unresolved"
            ? "unresolved"
            : classify(
                relativePath,
                node,
                target,
                provenance,
                contextualTypeProvenance,
                hasSemanticDeclaration(checker, contextualType),
                expressionIsUnknown,
              );
        const reason = `${category} classification from AST shape, contextual target, and declaration provenance`;
        rows.push({
          category,
          contextualTarget: contextual,
          disposition: dispositionFor(category),
          enclosingDeclaration: enclosing,
          fingerprint,
          id: `typescript|${relativePath}|${enclosing}|${fingerprint}|${ordinal}`,
          ordinal,
          ownerItem: ownerFor(category, relativePath, target),
          path: relativePath,
          provenance,
          reason,
          sourceEvidence: `target=${target}; contextual=${contextual ?? "<none>"}; ${provenance}`,
          target,
          targetResolution,
        });
      }
      ts.forEachChild(node, visit);
    };
    visit(sourceFile);
  }
  return rows.sort((left, right) => left.id.localeCompare(right.id));
};

export const extractTypeScriptSites = (root: string, roots: readonly string[] = TYPESCRIPT_ROOTS): TypeScriptSite[] =>
  extractTypeScriptSitesFromScan(createTypeScriptProgramScan(root, roots));
