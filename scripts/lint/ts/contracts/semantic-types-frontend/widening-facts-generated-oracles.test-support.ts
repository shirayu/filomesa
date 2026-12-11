import ts from "@typescript/typescript6";

export type GeneratedClosedSourceFamily = "indexed_runtime_map" | "singleton" | "type_only";

export interface GeneratedClosedSourceOracle {
  readonly family: GeneratedClosedSourceFamily;
  readonly runtimeName?: string;
  readonly runtimeSymbol?: ts.Symbol;
  readonly typeName: string;
  readonly typeSymbol: ts.Symbol;
}

export interface GeneratedAliasSyntaxInventory {
  readonly indexedRuntimeMap: readonly string[];
  readonly otherClosed: readonly string[];
  readonly otherNonClosed: readonly string[];
  readonly singleton: readonly string[];
}

export interface GeneratedSemanticBrandOracle {
  readonly typeName: string;
  readonly typeSymbol: ts.Symbol;
}

export const GENERATED_SINGLETON_SOURCE_PAIRS = [
  { typeName: "AuthCsrfHeaderName", runtimeName: "AUTH_CSRF_HEADER_NAME" },
  { typeName: "ChatExportFilenameContract", runtimeName: "CHAT_EXPORT_FILENAME_CONTRACT" },
  { typeName: "RuntimeContractVersion", runtimeName: "RUNTIME_CONTRACT_VERSION" },
] as const;

const normalizedFileName = (fileName: string): string => fileName.replaceAll("\\", "/");

const generatedContractSourceFiles = (program: ts.Program): readonly ts.SourceFile[] =>
  program.getSourceFiles().filter((sourceFile) =>
    // regex: justified - parses repository source for repository analysis or contract tooling
    /\/types\/(api|workflow)\/contracts\.gen\.ts$/.test(normalizedFileName(sourceFile.fileName)),
  );

const generatedSourceFile = (program: ts.Program, suffix: string): ts.SourceFile => {
  const matches = program
    .getSourceFiles()
    .filter((sourceFile) => normalizedFileName(sourceFile.fileName).endsWith(suffix));
  if (matches.length !== 1) throw new Error(`expected one generated module ending ${suffix}, found ${matches.length}`);
  const [sourceFile] = matches;
  if (!sourceFile) throw new Error(`generated module is missing: ${suffix}`);
  return sourceFile;
};

const exportsByName = (sourceFile: ts.SourceFile, checker: ts.TypeChecker): ReadonlyMap<string, ts.Symbol> => {
  const moduleSymbol = checker.getSymbolAtLocation(sourceFile);
  if (!moduleSymbol) throw new Error(`generated module symbol is missing: ${sourceFile.fileName}`);
  return new Map(checker.getExportsOfModule(moduleSymbol).map((symbol) => [symbol.getName(), symbol]));
};

const requiredExport = (exports: ReadonlyMap<string, ts.Symbol>, name: string): ts.Symbol => {
  const symbol = exports.get(name);
  if (!symbol) throw new Error(`generated export is missing: ${name}`);
  return symbol;
};

export const generatedExportSymbol = (sourceFile: ts.SourceFile, checker: ts.TypeChecker, name: string): ts.Symbol =>
  requiredExport(exportsByName(sourceFile, checker), name);

const unwrapTypeNode = (node: ts.TypeNode): ts.TypeNode =>
  ts.isParenthesizedTypeNode(node) ? unwrapTypeNode(node.type) : node;

const indexedRuntimeName = (node: ts.TypeNode): string | undefined => {
  const type = unwrapTypeNode(node);
  if (!ts.isIndexedAccessTypeNode(type)) return undefined;
  const objectType = unwrapTypeNode(type.objectType);
  const indexType = unwrapTypeNode(type.indexType);
  if (!ts.isTypeQueryNode(objectType) || !ts.isIdentifier(objectType.exprName)) return undefined;
  if (!ts.isTypeOperatorNode(indexType) || indexType.operator !== ts.SyntaxKind.KeyOfKeyword) return undefined;
  const keyedType = unwrapTypeNode(indexType.type);
  if (!ts.isTypeQueryNode(keyedType) || !ts.isIdentifier(keyedType.exprName)) return undefined;
  return keyedType.exprName.text === objectType.exprName.text ? objectType.exprName.text : undefined;
};

const aliasFamily = (node: ts.TypeNode): GeneratedClosedSourceFamily => {
  const type = unwrapTypeNode(node);
  if (ts.isTypeQueryNode(type) && ts.isIdentifier(type.exprName)) return "singleton";
  return indexedRuntimeName(type) ? "indexed_runtime_map" : "type_only";
};

const runtimeNameForAlias = (declaration: ts.TypeAliasDeclaration): string | undefined => {
  const type = unwrapTypeNode(declaration.type);
  if (ts.isTypeQueryNode(type) && ts.isIdentifier(type.exprName)) return type.exprName.text;
  return indexedRuntimeName(type);
};

const isClosedStringAlias = (declaration: ts.TypeAliasDeclaration, checker: ts.TypeChecker): boolean => {
  const type = checker.getTypeFromTypeNode(declaration.type);
  const members = type.isUnion() ? type.types : [type];
  return members.length > 0 && members.every((member) => Boolean(member.flags & ts.TypeFlags.StringLiteral));
};

interface GeneratedAliasDeclaration {
  readonly declaration: ts.TypeAliasDeclaration;
  readonly exports: ReadonlyMap<string, ts.Symbol>;
  readonly family: GeneratedClosedSourceFamily;
  readonly isClosed: boolean;
}

const generatedAliasDeclarations = (
  program: ts.Program,
  checker: ts.TypeChecker,
): readonly GeneratedAliasDeclaration[] =>
  generatedContractSourceFiles(program).flatMap((sourceFile) => {
    const exports = exportsByName(sourceFile, checker);
    return sourceFile.statements.filter(ts.isTypeAliasDeclaration).flatMap((declaration) =>
      exports.has(declaration.name.text)
        ? [
            {
              declaration,
              exports,
              family: aliasFamily(declaration.type),
              isClosed: isClosedStringAlias(declaration, checker),
            },
          ]
        : [],
    );
  });

export const generatedAliasSyntaxInventory = (
  program: ts.Program,
  checker: ts.TypeChecker,
): GeneratedAliasSyntaxInventory => {
  const inventory = {
    singleton: [] as string[],
    indexedRuntimeMap: [] as string[],
    otherClosed: [] as string[],
    otherNonClosed: [] as string[],
  };
  for (const alias of generatedAliasDeclarations(program, checker)) {
    const name = alias.declaration.name.text;
    if (alias.family === "singleton") inventory.singleton.push(name);
    else if (alias.family === "indexed_runtime_map") inventory.indexedRuntimeMap.push(name);
    else if (alias.isClosed) inventory.otherClosed.push(name);
    else inventory.otherNonClosed.push(name);
  }
  return {
    singleton: inventory.singleton.sort(),
    indexedRuntimeMap: inventory.indexedRuntimeMap.sort(),
    otherClosed: inventory.otherClosed.sort(),
    otherNonClosed: inventory.otherNonClosed.sort(),
  };
};

const expectedSingletonRuntimeName = (typeName: string): string => {
  const pair = GENERATED_SINGLETON_SOURCE_PAIRS.find((item) => item.typeName === typeName);
  if (!pair) throw new Error(`generated singleton identity oracle is missing: ${typeName}`);
  return pair.runtimeName;
};

export const generatedClosedSourceOracles = (
  program: ts.Program,
  checker: ts.TypeChecker,
): readonly GeneratedClosedSourceOracle[] =>
  generatedAliasDeclarations(program, checker).flatMap(({ declaration, exports, family, isClosed }) => {
    if (!isClosed) return [];
    const typeName = declaration.name.text;
    const parsedRuntimeName = runtimeNameForAlias(declaration);
    const runtimeName = family === "singleton" ? expectedSingletonRuntimeName(typeName) : parsedRuntimeName;
    if (family === "singleton" && parsedRuntimeName !== runtimeName) {
      throw new Error(`generated singleton runtime owner mismatch: ${typeName}`);
    }
    return [
      {
        family,
        typeName,
        typeSymbol: requiredExport(exports, typeName),
        ...(runtimeName ? { runtimeName, runtimeSymbol: requiredExport(exports, runtimeName) } : {}),
      },
    ];
  });

export const generatedSemanticBrandOracles = (
  program: ts.Program,
  checker: ts.TypeChecker,
): readonly GeneratedSemanticBrandOracle[] => {
  const sourceFile = generatedSourceFile(program, "/types/semantic-types.gen.ts");
  const exports = exportsByName(sourceFile, checker);
  return sourceFile.statements.filter(ts.isTypeAliasDeclaration).flatMap((declaration) => {
    const type = unwrapTypeNode(declaration.type);
    if (
      !ts.isTypeReferenceNode(type) ||
      !ts.isIdentifier(type.typeName) ||
      type.typeName.text !== "SemanticIdentifier"
    ) {
      return [];
    }
    return [{ typeName: declaration.name.text, typeSymbol: requiredExport(exports, declaration.name.text) }];
  });
};
