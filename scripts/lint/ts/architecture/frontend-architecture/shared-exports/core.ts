import fs from "node:fs/promises";
import path from "node:path";
import type { TSESTree } from "@typescript-eslint/typescript-estree";
import { parse } from "@typescript-eslint/typescript-estree";
import { identifierOrStringLiteralName, stringLiteralValue } from "../ast-utils.js";
import { getSubFeatureInfoFromFilePath } from "../subfeature-utils.js";
import type { ExportIndex } from "./types.js";

type NamedExportDeclaration = NonNullable<TSESTree.ExportNamedDeclaration["declaration"]>;
type DefaultExportDeclaration = TSESTree.ExportDefaultDeclaration["declaration"];

const FILE_EXTENSIONS = [".ts", ".tsx"];

function isSharedModule(filePath: string, srcRoot: string): boolean {
  const info = getSubFeatureInfoFromFilePath(filePath, srcRoot);
  return !!info && info.subFeature === "shared";
}

async function resolveFilePath(basePath: string): Promise<string | null> {
  const hasExtension = path.extname(basePath).length > 0;
  if (hasExtension) {
    try {
      await fs.access(basePath);
      return basePath;
    } catch {
      return null;
    }
  }

  for (const ext of FILE_EXTENSIONS) {
    const candidate = `${basePath}${ext}`;
    try {
      await fs.access(candidate);
      return candidate;
    } catch {
      // continue
    }
  }

  for (const ext of FILE_EXTENSIONS) {
    const candidate = path.join(basePath, `index${ext}`);
    try {
      await fs.access(candidate);
      return candidate;
    } catch {
      // continue
    }
  }

  return null;
}

async function resolveImportPath(importPath: string, currentFile: string, srcRoot: string): Promise<string | null> {
  if (importPath.startsWith("@/")) {
    const resolved = path.join(srcRoot, importPath.substring(2));
    return resolveFilePath(resolved);
  }

  if (importPath.startsWith(".")) {
    const resolved = path.resolve(path.dirname(currentFile), importPath);
    return resolveFilePath(resolved);
  }

  return null;
}

function collectExportedNamesFromDeclaration(decl: NamedExportDeclaration): string[] {
  if ("id" in decl && decl.id && decl.id.type === "Identifier") {
    return [decl.id.name];
  }

  if (decl.type === "VariableDeclaration") {
    const names: string[] = [];
    for (const d of decl.declarations) {
      if (d.id.type === "Identifier") {
        names.push(d.id.name);
      }
    }
    return names;
  }

  return [];
}

function getDeclarationKind(decl: NamedExportDeclaration | DefaultExportDeclaration): string {
  switch (decl.type) {
    case "FunctionDeclaration":
      return "function";
    case "ClassDeclaration":
      return "class";
    case "TSTypeAliasDeclaration":
      return "type";
    case "TSInterfaceDeclaration":
      return "interface";
    case "TSEnumDeclaration":
      return "enum";
    case "TSModuleDeclaration":
      return "namespace";
    case "VariableDeclaration":
      return decl.kind;
    default:
      return "unknown";
  }
}

function isTypeOnlyName(name: string, exported: Map<string, string>): boolean {
  return exported.get(name) === "type" || exported.get(name) === "interface";
}

function addExportSpecifier(
  exported: Map<string, string>,
  spec: TSESTree.ExportSpecifier,
  targetExports?: Map<string, string>,
): void {
  const exportedName = identifierOrStringLiteralName(spec.exported);
  if (!targetExports) {
    exported.set(exportedName, "reexport");
    return;
  }
  const localName = identifierOrStringLiteralName(spec.local);
  const kind = targetExports.get(localName);
  if (!kind) {
    exported.set(exportedName, "reexport");
    return;
  }
  if (spec.exportKind === "type" || isTypeOnlyName(localName, targetExports)) {
    exported.set(exportedName, "type");
    return;
  }
  exported.set(exportedName, kind);
}

function addDeclarationExports(node: TSESTree.ExportNamedDeclaration, exported: Map<string, string>): void {
  if (!node.declaration) {
    return;
  }
  for (const name of collectExportedNamesFromDeclaration(node.declaration)) {
    exported.set(name, getDeclarationKind(node.declaration));
  }
}

function addExportSpecifiers(node: TSESTree.ExportNamedDeclaration, exported: Map<string, string>): void {
  for (const spec of node.specifiers) {
    if (spec.type === "ExportSpecifier") {
      addExportSpecifier(exported, spec);
    } else if (spec.type === "ExportNamespaceSpecifier") {
      exported.set(identifierOrStringLiteralName(spec.exported), "namespace");
    }
  }
}

async function addReexportedSpecifiers(
  node: TSESTree.ExportNamedDeclaration,
  filePath: string,
  srcRoot: string,
  exportIndex: ExportIndex,
  visiting: Set<string>,
  exported: Map<string, string>,
): Promise<void> {
  if (!node.source || node.specifiers.length === 0) {
    return;
  }

  const importPath = stringLiteralValue(node.source);
  if (importPath === null) {
    return;
  }
  const target = await resolveImportPath(importPath, filePath, srcRoot);
  if (!target) {
    return;
  }

  const targetExports = await buildExportsForFile(target, srcRoot, exportIndex, visiting);
  for (const spec of node.specifiers) {
    if (spec.type === "ExportSpecifier") {
      addExportSpecifier(exported, spec, targetExports);
    }
  }
}

async function addNamedDeclarationExports(
  node: TSESTree.ExportNamedDeclaration,
  filePath: string,
  srcRoot: string,
  exportIndex: ExportIndex,
  visiting: Set<string>,
  exported: Map<string, string>,
): Promise<void> {
  addDeclarationExports(node, exported);
  addExportSpecifiers(node, exported);
  await addReexportedSpecifiers(node, filePath, srcRoot, exportIndex, visiting, exported);
}

function addDefaultExport(node: TSESTree.ExportDefaultDeclaration, exported: Map<string, string>): void {
  if ("declaration" in node && node.declaration && "type" in node.declaration) {
    exported.set("default", getDeclarationKind(node.declaration));
  } else {
    exported.set("default", "default");
  }
}

async function addExportAll(
  node: TSESTree.ExportAllDeclaration,
  filePath: string,
  srcRoot: string,
  exportIndex: ExportIndex,
  visiting: Set<string>,
  exported: Map<string, string>,
): Promise<void> {
  if (!node.source) {
    return;
  }
  if (node.exported?.type === "Identifier") {
    exported.set(node.exported.name, "namespace");
    return;
  }

  const importPath = stringLiteralValue(node.source);
  if (importPath === null) {
    return;
  }
  const target = await resolveImportPath(importPath, filePath, srcRoot);
  if (!target) {
    return;
  }

  const targetExports = await buildExportsForFile(target, srcRoot, exportIndex, visiting);
  for (const [name, kind] of targetExports) {
    if (name !== "default") {
      exported.set(name, kind);
    }
  }
}

async function parseExportsFromAst(
  ast: TSESTree.Program,
  filePath: string,
  srcRoot: string,
  exportIndex: ExportIndex,
  visiting: Set<string>,
): Promise<Map<string, string>> {
  const exported = new Map<string, string>();
  for (const node of ast.body) {
    if (node.type === "ExportNamedDeclaration") {
      await addNamedDeclarationExports(node, filePath, srcRoot, exportIndex, visiting, exported);
    } else if (node.type === "ExportDefaultDeclaration") {
      addDefaultExport(node, exported);
    } else if (node.type === "ExportAllDeclaration") {
      await addExportAll(node, filePath, srcRoot, exportIndex, visiting, exported);
    }
  }
  return exported;
}

export async function buildExportsForFile(
  filePath: string,
  srcRoot: string,
  exportIndex: ExportIndex,
  visiting: Set<string>,
): Promise<Map<string, string>> {
  if (exportIndex.has(filePath)) {
    return exportIndex.get(filePath)!;
  }
  if (visiting.has(filePath)) {
    return new Map();
  }

  visiting.add(filePath);
  const content = await fs.readFile(filePath, "utf-8");
  const ast = parse(content, {
    loc: true,
    range: true,
    jsx: true,
    errorOnUnknownASTType: false,
    errorOnTypeScriptSyntacticAndSemanticIssues: false,
    filePath: filePath,
  });

  const exported = await parseExportsFromAst(ast, filePath, srcRoot, exportIndex, visiting);
  exportIndex.set(filePath, exported);
  visiting.delete(filePath);
  return exported;
}

export async function getSharedExportedNames(
  importPath: string,
  currentFile: string,
  srcRoot: string,
  exportIndex: ExportIndex,
): Promise<string[] | null> {
  const resolved = await resolveImportPath(importPath, currentFile, srcRoot);
  if (!resolved) {
    return null;
  }
  if (!isSharedModule(resolved, srcRoot)) {
    return null;
  }
  const exports = await buildExportsForFile(resolved, srcRoot, exportIndex, new Set());
  return Array.from(exports.keys());
}
