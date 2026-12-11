import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type {
  TypeScriptDoubleAssertionRuntimeSite,
  TypeScriptDoubleAssertionScan,
} from "../cast_inventory/double_assertions";

type DoubleAssertionRegistration = Readonly<{
  readonly declarationKind: "variable";
  readonly path: string;
  readonly entries: readonly Readonly<{
    readonly declaration: ts.VariableDeclaration;
    readonly symbol: ts.Symbol;
  }>[];
}>;

const SEMANTIC_TYPES_ARTIFACT = "config/schema/semantic-types.gen.json";

const isRecord = (value: unknown): value is Readonly<Record<string, unknown>> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

const generatedSemanticConstructorNames = (root: string): ReadonlySet<string> => {
  const document: unknown = JSON.parse(fs.readFileSync(path.join(root, SEMANTIC_TYPES_ARTIFACT), "utf8"));
  if (!isRecord(document) || !Array.isArray(document.frontend_brands)) {
    throw new Error(`invalid semantic type artifact: ${SEMANTIC_TYPES_ARTIFACT}`);
  }
  const names = document.frontend_brands.map((brand) =>
    isRecord(brand) && typeof brand.typescript_type === "string" ? brand.typescript_type : undefined,
  );
  // regex: justified - parses repository source for repository analysis or contract tooling
  if (names.some((name) => name === undefined || !/^[A-Z][A-Za-z0-9]*$/.test(name))) {
    throw new Error(`invalid semantic type artifact: ${SEMANTIC_TYPES_ARTIFACT}`);
  }
  return new Set(names.filter((name): name is string => name !== undefined).map((name) => `trusted${name}`));
};

const normalized = (value: string): string => path.resolve(value).replaceAll("\\", "/");

const sourceFileForSite = (
  site: TypeScriptDoubleAssertionRuntimeSite,
  scan: TypeScriptDoubleAssertionScan,
  root: string,
) =>
  scan.program
    .getSourceFiles()
    .find((sourceFile) => normalized(sourceFile.fileName) === normalized(path.join(root, site.path)));

const topLevelVariableEntry = (
  sourceFile: ts.SourceFile,
  checker: ts.TypeChecker,
  name: string,
): Readonly<{ declaration: ts.VariableDeclaration; symbol: ts.Symbol }> | undefined => {
  for (const statement of sourceFile.statements) {
    if (!ts.isVariableStatement(statement)) continue;
    for (const declaration of statement.declarationList.declarations) {
      if (!ts.isIdentifier(declaration.name) || declaration.name.text !== name) continue;
      const symbol = checker.getSymbolAtLocation(declaration.name);
      return symbol ? { declaration, symbol } : undefined;
    }
  }
  return undefined;
};

const canonicalSymbol = (checker: ts.TypeChecker, symbol: ts.Symbol | undefined): ts.Symbol | undefined =>
  symbol && symbol.flags & ts.SymbolFlags.Alias ? checker.getAliasedSymbol(symbol) : symbol;

const registrationFor = (
  site: TypeScriptDoubleAssertionRuntimeSite,
  scan: TypeScriptDoubleAssertionScan,
  root: string,
): DoubleAssertionRegistration | undefined => {
  const sourceFile = sourceFileForSite(site, scan, root);
  if (!sourceFile) return undefined;
  const names =
    site.path === "frontend/src/types/semantic-types.gen.ts"
      ? generatedSemanticConstructorNames(root)
      : site.path === "scripts/lint/ts/contracts/semantic-types-frontend/shared.ts"
        ? new Set(["getTokenAtPosition"])
        : undefined;
  if (!names) return undefined;
  const entries: Array<Readonly<{ declaration: ts.VariableDeclaration; symbol: ts.Symbol }>> = [];
  for (const name of names) {
    const entry = topLevelVariableEntry(sourceFile, scan.checker, name);
    if (entry) entries.push({ ...entry, symbol: canonicalSymbol(scan.checker, entry.symbol) ?? entry.symbol });
  }
  return { declarationKind: "variable", path: site.path, entries };
};

export const isRegisteredDoubleAssertion = (
  site: TypeScriptDoubleAssertionRuntimeSite,
  scan: TypeScriptDoubleAssertionScan,
  root = process.cwd(),
): boolean => {
  const registration = registrationFor(site, scan, root);
  const resolvedSiteSymbol = canonicalSymbol(scan.checker, site.symbolIdentity);
  const registeredEntry = registration?.entries.find((entry) => entry.symbol === resolvedSiteSymbol);
  return (
    site.declarationKind === registration?.declarationKind &&
    site.declarationScope === "module" &&
    resolvedSiteSymbol !== undefined &&
    registeredEntry?.declaration === site.declarationIdentity
  );
};

export const validateDoubleAssertionSites = (scan: TypeScriptDoubleAssertionScan, root = process.cwd()): string[] =>
  scan.sites
    .filter((site) => !isRegisteredDoubleAssertion(site, scan, root))
    .map(
      (site) =>
        `unregistered TypeScript double assertion: ${site.path}:${site.line}:${site.column} ` +
        `(${site.symbol} -> ${site.target})`,
    );
