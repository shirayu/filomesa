import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

// regex: justified - parses repository source for repository analysis or contract tooling
const TEST_FILE_PATTERN = /\.(?:test|spec|stories)\.tsx?$/;
const MAX_EXPLICIT_PROPS = 7;
const EXEMPTION_COMMENT = "lint: props-count-exempt -";
const WEAK_EXEMPTION_REASONS = new Set(["todo", "temporary", "temp", "tbd"]);
const UI_EXTERNAL_PRIMITIVE_NAMES = new Set(["Sonner"]);

const GENERATED_PATH_MARKERS = ["/types/api/", "/types/workflow/", "/generated/", ".gen."];

const toRepoRelative = (rootDir: string, filePath: string): string =>
  path.relative(rootDir, filePath).replaceAll(path.sep, "/");

const shouldSkip = (rootDir: string, filePath: string): boolean => {
  const relativePath = toRepoRelative(rootDir, filePath);
  return (
    relativePath.startsWith("frontend/src/types/") ||
    relativePath.includes("/__tests__/") ||
    TEST_FILE_PATTERN.test(relativePath) ||
    GENERATED_PATH_MARKERS.some((marker) => relativePath.includes(marker))
  );
};

const isPropsName = (name: string): boolean => name === "Props" || name.endsWith("Props");

const issueAt = (rootDir: string, filePath: string, source: ts.SourceFile, node: ts.Node, message: string): Issue => {
  const { line, character } = source.getLineAndCharacterOfPosition(node.getStart(source));
  return {
    file: toRepoRelative(rootDir, filePath),
    line: line + 1,
    column: character + 1,
    message,
  };
};

const explicitMemberCount = (members: ts.NodeArray<ts.TypeElement>): number =>
  members.filter((member) => ts.isPropertySignature(member) || ts.isMethodSignature(member)).length;

type DeclarationIndex = ReadonlyMap<string, ts.InterfaceDeclaration | ts.TypeAliasDeclaration>;

type ExemptionState = "none" | "valid" | "invalid";

export const isInvalidPropsCountExemptionReason = (reason: string): boolean => {
  const normalizedReason = reason.trim().toLowerCase();
  return normalizedReason.length === 0 || WEAK_EXEMPTION_REASONS.has(normalizedReason);
};

const exemptionState = (source: ts.SourceFile, node: ts.Node): ExemptionState => {
  const fullText = source.getFullText();
  const comments = ts.getLeadingCommentRanges(fullText, node.getFullStart()) ?? [];
  const leadingText = comments.map((comment) => fullText.slice(comment.pos, comment.end)).join("\n");
  const markerIndex = leadingText.lastIndexOf(EXEMPTION_COMMENT);
  if (markerIndex === -1) return "none";

  const reason = leadingText
    .slice(markerIndex + EXEMPTION_COMMENT.length)
    // regex: justified - parses repository source for repository analysis or contract tooling
    .split(/\r?\n/, 1)[0]
    // regex: justified - parses repository source for repository analysis or contract tooling
    .replace(/\*\/$/, "")
    .trim();
  if (isInvalidPropsCountExemptionReason(reason)) return "invalid";
  return "valid";
};

const typeReferenceName = (node: ts.TypeReferenceNode): string => {
  if (ts.isIdentifier(node.typeName)) return node.typeName.text;
  return node.typeName.getText();
};

const firstTypeArgument = (node: ts.TypeReferenceNode): ts.TypeNode | undefined => node.typeArguments?.[0];

const isComponentPropsReference = (node: ts.TypeNode): node is ts.TypeReferenceNode => {
  if (!ts.isTypeReferenceNode(node)) return false;
  // regex: justified - parses repository source for repository analysis or contract tooling
  return /(?:^|\.)ComponentProps(?:WithRef|WithoutRef)?$/.test(typeReferenceName(node));
};

const isIntrinsicComponentProps = (node: ts.TypeReferenceNode): boolean => {
  const argument = firstTypeArgument(node);
  return Boolean(argument && ts.isLiteralTypeNode(argument) && ts.isStringLiteral(argument.literal));
};

const isPrimitiveTypeofReference = (node: ts.TypeReferenceNode): boolean => {
  const argument = firstTypeArgument(node);
  return Boolean(
    argument &&
      ts.isTypeQueryNode(argument) &&
      // regex: justified - parses repository source for repository analysis or contract tooling
      (/Primitive\b/.test(argument.exprName.getText()) || UI_EXTERNAL_PRIMITIVE_NAMES.has(argument.exprName.getText())),
  );
};

const isVariantPropsReference = (node: ts.TypeNode): boolean =>
  // regex: justified - parses repository source for repository analysis or contract tooling
  ts.isTypeReferenceNode(node) && /(?:^|\.)VariantProps$/.test(typeReferenceName(node));

const isProductComponentPropsReference = (node: ts.TypeNode, relativePath: string): node is ts.TypeReferenceNode => {
  if (!isComponentPropsReference(node) || isIntrinsicComponentProps(node)) return false;
  if (relativePath.startsWith("frontend/src/components/ui/") && isPrimitiveTypeofReference(node)) return false;
  const argument = firstTypeArgument(node);
  return Boolean(argument && ts.isTypeQueryNode(argument));
};

const findProductComponentPropsReference = (node: ts.TypeNode, relativePath: string): ts.TypeReferenceNode | null => {
  if (isProductComponentPropsReference(node, relativePath)) return node;
  if (isVariantPropsReference(node)) return null;

  let found: ts.TypeReferenceNode | null = null;
  const visit = (child: ts.Node): void => {
    if (found) return;
    if (ts.isTypeNode(child)) {
      const match = findProductComponentPropsReference(child, relativePath);
      if (match) {
        found = match;
        return;
      }
    }
    ts.forEachChild(child, visit);
  };
  ts.forEachChild(node, visit);
  return found;
};

const typeLiteralCounts = (
  node: ts.TypeNode,
  declarations: DeclarationIndex,
  seen: ReadonlySet<string> = new Set(),
): Array<{ node: ts.Node; count: number }> => {
  if (ts.isTypeLiteralNode(node)) return [{ node, count: explicitMemberCount(node.members) }];
  if (ts.isIntersectionTypeNode(node)) return node.types.flatMap((type) => typeLiteralCounts(type, declarations, seen));
  if (!ts.isTypeReferenceNode(node) || !ts.isIdentifier(node.typeName)) return [];

  const typeName = node.typeName.text;
  if (seen.has(typeName)) return [];
  const declaration = declarations.get(typeName);
  if (!declaration) return [];

  const nextSeen = new Set(seen);
  nextSeen.add(typeName);
  if (ts.isInterfaceDeclaration(declaration)) {
    return [{ node: declaration.name, count: explicitMemberCount(declaration.members) }];
  }
  return typeLiteralCounts(declaration.type, declarations, nextSeen);
};

const findProductComponentPropsReferences = (node: ts.Node, relativePath: string): ts.TypeReferenceNode[] => {
  const references: ts.TypeReferenceNode[] = [];
  const visit = (child: ts.Node): void => {
    if (ts.isTypeNode(child)) {
      const reference = findProductComponentPropsReference(child, relativePath);
      if (reference) {
        references.push(reference);
        return;
      }
    }
    ts.forEachChild(child, visit);
  };
  ts.forEachChild(node, visit);
  return references;
};

const declarationIndex = (source: ts.SourceFile): DeclarationIndex => {
  const declarations = new Map<string, ts.InterfaceDeclaration | ts.TypeAliasDeclaration>();
  for (const statement of source.statements) {
    if (
      (ts.isInterfaceDeclaration(statement) || ts.isTypeAliasDeclaration(statement)) &&
      !declarations.has(statement.name.text)
    ) {
      declarations.set(statement.name.text, statement);
    }
  }
  return declarations;
};

const totalExplicitMemberCount = (
  counts: Array<{ node: ts.Node; count: number }>,
): { node: ts.Node; count: number } | null => {
  const count = counts.reduce((sum, item) => sum + item.count, 0);
  const firstCountedNode = counts.find((item) => item.count > 0)?.node ?? counts[0]?.node;
  return firstCountedNode ? { node: firstCountedNode, count } : null;
};

const isSimpleHeritagePropsForward = (declaration: ts.InterfaceDeclaration): boolean =>
  declaration.members.length === 0 &&
  (declaration.heritageClauses ?? []).some((heritage) => heritage.token === ts.SyntaxKind.ExtendsKeyword);

const shouldCountInterfaceHeritage = (declaration: ts.InterfaceDeclaration): boolean => {
  if (!isPropsName(declaration.name.text)) return false;
  if (isSimpleHeritagePropsForward(declaration)) return false;
  return declaration.members.length > 0;
};

const interfaceCounts = (
  declaration: ts.InterfaceDeclaration,
  declarations: DeclarationIndex,
): Array<{ node: ts.Node; count: number }> => {
  const counts: Array<{ node: ts.Node; count: number }> = [
    { node: declaration.name, count: explicitMemberCount(declaration.members) },
  ];
  if (!shouldCountInterfaceHeritage(declaration)) return counts;
  for (const heritage of declaration.heritageClauses ?? []) {
    counts.push(...heritage.types.flatMap((type) => typeLiteralCounts(type, declarations)));
  }
  return counts;
};

const invalidExemptionIssue = (
  rootDir: string,
  filePath: string,
  source: ts.SourceFile,
  node: ts.Node,
  typeName: string,
): Issue =>
  issueAt(
    rootDir,
    filePath,
    source,
    node,
    `Invalid props-count exemption for ${typeName}. Use '${EXEMPTION_COMMENT} <stable boundary reason>'.`,
  );

const oversizedPropsIssue = (
  rootDir: string,
  filePath: string,
  source: ts.SourceFile,
  node: ts.Node,
  typeName: string,
  count: number,
): Issue =>
  issueAt(
    rootDir,
    filePath,
    source,
    node,
    `${typeName} declares ${count} explicit custom props. Split ownership or group a coherent workflow contract before exceeding ${MAX_EXPLICIT_PROPS}.`,
  );

const productReexportIssue = (
  rootDir: string,
  filePath: string,
  source: ts.SourceFile,
  node: ts.Node,
  typeName: string,
): Issue =>
  issueAt(
    rootDir,
    filePath,
    source,
    node,
    `${typeName} republishes product component props through ComponentProps<typeof ...>. Keep product props owned by the component instead of re-exporting the surface.`,
  );

const checkInterfaceDeclaration = (
  rootDir: string,
  filePath: string,
  source: ts.SourceFile,
  declaration: ts.InterfaceDeclaration,
  typeName: string,
  declarations: DeclarationIndex,
): Issue[] => {
  const issues: Issue[] = [];
  const total = totalExplicitMemberCount(interfaceCounts(declaration, declarations));
  if (total && total.count > MAX_EXPLICIT_PROPS) {
    issues.push(oversizedPropsIssue(rootDir, filePath, source, total.node, typeName, total.count));
  }

  const relativePath = toRepoRelative(rootDir, filePath);
  for (const reference of findProductComponentPropsReferences(declaration, relativePath)) {
    issues.push(productReexportIssue(rootDir, filePath, source, reference, typeName));
  }
  return issues;
};

const checkTypeAliasDeclaration = (
  rootDir: string,
  filePath: string,
  source: ts.SourceFile,
  declaration: ts.TypeAliasDeclaration,
  typeName: string,
  declarations: DeclarationIndex,
): Issue[] => {
  const issues: Issue[] = [];
  const total = totalExplicitMemberCount(typeLiteralCounts(declaration.type, declarations));
  if (total && total.count > MAX_EXPLICIT_PROPS) {
    issues.push(oversizedPropsIssue(rootDir, filePath, source, total.node, typeName, total.count));
  }

  const relativePath = toRepoRelative(rootDir, filePath);
  const reference = findProductComponentPropsReference(declaration.type, relativePath);
  if (reference) issues.push(productReexportIssue(rootDir, filePath, source, reference, typeName));
  return issues;
};

const checkDeclaration = (
  rootDir: string,
  filePath: string,
  source: ts.SourceFile,
  declaration: ts.InterfaceDeclaration | ts.TypeAliasDeclaration,
  declarations: DeclarationIndex,
): Issue[] => {
  const typeName = declaration.name.text;
  if (!isPropsName(typeName)) return [];

  const exemption = exemptionState(source, declaration);
  const issues: Issue[] = [];
  if (exemption === "invalid") {
    issues.push(invalidExemptionIssue(rootDir, filePath, source, declaration.name, typeName));
  }
  if (exemption === "valid") return issues;

  issues.push(
    ...(ts.isInterfaceDeclaration(declaration)
      ? checkInterfaceDeclaration(rootDir, filePath, source, declaration, typeName, declarations)
      : checkTypeAliasDeclaration(rootDir, filePath, source, declaration, typeName, declarations)),
  );
  return issues;
};

const checkFile = (rootDir: string, filePath: string): Issue[] => {
  if (shouldSkip(rootDir, filePath)) return [];
  const source = ts.createSourceFile(
    filePath,
    fs.readFileSync(filePath, "utf8"),
    ts.ScriptTarget.Latest,
    true,
    filePath.endsWith(".tsx") ? ts.ScriptKind.TSX : ts.ScriptKind.TS,
  );
  const issues: Issue[] = [];
  const declarations = declarationIndex(source);

  const visit = (node: ts.Node): void => {
    if (ts.isInterfaceDeclaration(node) || ts.isTypeAliasDeclaration(node)) {
      issues.push(...checkDeclaration(rootDir, filePath, source, node, declarations));
    }
    ts.forEachChild(node, visit);
  };

  ts.forEachChild(source, visit);
  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  const sourceRoot = path.join(rootDir, "frontend", "src");
  return collectRepositoryFiles([sourceRoot], { extensions: [".ts", ".tsx"] }).flatMap((filePath) =>
    checkFile(rootDir, filePath),
  );
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "Frontend props count check passed.");
}
