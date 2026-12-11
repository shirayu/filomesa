import fs from "node:fs/promises";
import path from "node:path";
import { parse } from "@typescript-eslint/typescript-estree";
import { extractRawTanstackQueryHookUses } from "./ast-utils.js";
import { applySharedUsageViolations, buildSharedUsageStatsWithKinds } from "./checker-helpers.js";
import { collectFilesToCheck } from "./checker-io.js";
import { getSharedExportedNames } from "./shared-exports/core.js";
import { collectSharedExportsByFeature } from "./shared-exports/scan.js";
import { mapSharedSymbols, recordSharedUsage } from "./shared-usage.js";
import type { SubFeatureInfo } from "./subfeature-utils.js";
import {
  getFeatureAreaFromFilePath,
  getFeatureFromPagesPath,
  getSubFeatureInfoFromFilePath,
  getSubFeatureInfoFromImportPath,
  isCrossCuttingPath,
  toSubFeatureKey,
} from "./subfeature-utils.js";
import type {
  DependencyViolation,
  FeatureStatistics,
  LayerInfo,
  LayerStatistics,
  SharedUsageStats,
  SubFeatureStatistics,
} from "./types.js";
import { CROSS_CUTTING_LAYERS, LayerType } from "./types.js";
import {
  countLinesOfCode,
  createEmptyDependencyCount,
  createEmptyLayerStats,
  extractImportsFromAST,
  getImportedLayerAndFeature,
  getLayerAndFeatureFromPath,
  incrementDependencyCount,
  isViolation,
} from "./utils.js";

const RAW_TANSTACK_QUERY_HOOK_OWNERS = new Set([
  "hooks/api/useApiInfiniteQuery.ts",
  "hooks/api/useApiMutation.ts",
  "hooks/api/useApiQuery.ts",
]);

function toPosixPath(filePath: string): string {
  return filePath.split(path.sep).join("/");
}

function isApplicationCompositionRoot(filePath: string, srcRoot: string): boolean {
  const relativePath = toPosixPath(path.relative(srcRoot, filePath));
  return (
    relativePath === "App.tsx" ||
    relativePath === "application-layout-composition.tsx" ||
    relativePath === "application-route-composition.tsx" ||
    relativePath === "lazyPages.ts"
  );
}

function isDisallowedPageLogicFile(filePath: string, srcRoot: string, content: string): boolean {
  const relativePath = toPosixPath(path.relative(srcRoot, filePath));
  if (!relativePath.startsWith("pages/")) {
    return false;
  }
  if (relativePath.includes("/__tests__/")) {
    return false;
  }

  const hasHookExport =
    // regex: justified - parses repository source for repository analysis or contract tooling
    /\bexport\s+(?:default\s+)?(?:async\s+)?function\s+use[A-Z]\w*/.test(content) ||
    // regex: justified - parses repository source for repository analysis or contract tooling
    /\bexport\s+(?:const|let|var)\s+use[A-Z]\w*/.test(content) ||
    // regex: justified - parses repository source for repository analysis or contract tooling
    /\bexport\s*\{[^}]*\buse[A-Z]\w*\b[^}]*\}/.test(content);
  // regex: justified - parses repository source for repository analysis or contract tooling
  const hasBarrelReExport = /^\s*export\s+(?:\*|\{[^}]+\})\s+from\s+["'][^"']+["'];?\s*$/m.test(content);
  return hasHookExport || hasBarrelReExport;
}
export class FrontendArchitectureChecker {
  private readonly srcRoot: string;
  private readonly featuresDir: string;
  private readonly projectRoot: string;
  private violations: DependencyViolation[] = [];
  private featureStats: Map<string, FeatureStatistics> = new Map();
  private subFeatureStats: Map<string, SubFeatureStatistics> = new Map();
  private layerStats: Map<LayerType, LayerStatistics> = new Map();
  private sharedUsage: Map<string, Map<string, Set<string>>> = new Map();
  private sharedExportIndex: Map<string, Map<string, string>> = new Map();
  private sharedExportsByFeature: Map<string, Map<string, string>> = new Map();
  constructor(frontendRoot: string) {
    this.srcRoot = path.join(frontendRoot, "src");
    this.featuresDir = path.join(this.srcRoot, "features");
    this.projectRoot = path.dirname(frontendRoot);
    for (const layer of CROSS_CUTTING_LAYERS) {
      this.layerStats.set(layer, createEmptyLayerStats());
    }
  }
  private initializeFeatureStats(feature: string): void {
    if (!this.featureStats.has(feature)) {
      this.featureStats.set(feature, {
        name: feature,
        files: 0,
        linesOfCode: 0,
        violations: 0,
        dependencies: createEmptyDependencyCount(),
      });
    }
  }
  private initializeSubFeatureStats(feature: string, subFeature: string): void {
    const key = `${feature}/${subFeature}`;
    if (!this.subFeatureStats.has(key)) {
      this.subFeatureStats.set(key, {
        feature,
        name: subFeature,
        files: 0,
        linesOfCode: 0,
        violations: 0,
        dependencies: createEmptyDependencyCount(),
      });
    }
  }
  private incrementFileCount(fromLayerInfo: LayerInfo, subFeatureKey?: string): void {
    if (fromLayerInfo.layer === LayerType.FEATURE && fromLayerInfo.feature) {
      this.initializeFeatureStats(fromLayerInfo.feature);
      this.featureStats.get(fromLayerInfo.feature)!.files++;
      if (subFeatureKey) {
        this.subFeatureStats.get(subFeatureKey)!.files++;
      }
    } else if (this.layerStats.has(fromLayerInfo.layer)) {
      this.layerStats.get(fromLayerInfo.layer)!.files++;
    }
  }
  private updateLinesOfCode(fromLayerInfo: LayerInfo, loc: number, subFeatureKey?: string): void {
    if (fromLayerInfo.layer === LayerType.FEATURE && fromLayerInfo.feature) {
      this.featureStats.get(fromLayerInfo.feature)!.linesOfCode += loc;
      if (subFeatureKey) {
        this.subFeatureStats.get(subFeatureKey)!.linesOfCode += loc;
      }
    } else if (this.layerStats.has(fromLayerInfo.layer)) {
      this.layerStats.get(fromLayerInfo.layer)!.linesOfCode += loc;
    }
  }
  private updateDependencyCount(fromLayerInfo: LayerInfo, toLayer: LayerType, subFeatureKey?: string): void {
    if (fromLayerInfo.layer === LayerType.FEATURE && fromLayerInfo.feature) {
      incrementDependencyCount(this.featureStats.get(fromLayerInfo.feature)!.dependencies, toLayer);
      if (subFeatureKey) {
        incrementDependencyCount(this.subFeatureStats.get(subFeatureKey)!.dependencies, toLayer);
      }
    } else if (this.layerStats.has(fromLayerInfo.layer)) {
      incrementDependencyCount(this.layerStats.get(fromLayerInfo.layer)!.dependencies, toLayer);
    }
  }
  private getViolationType(fromLayerInfo: LayerInfo, toLayerInfo: LayerInfo): string {
    if (fromLayerInfo.layer === LayerType.FEATURE && toLayerInfo.layer === LayerType.FEATURE) {
      return `features/${fromLayerInfo.feature} → features/${toLayerInfo.feature}`;
    }
    if (fromLayerInfo.layer === LayerType.FEATURE && toLayerInfo.layer === LayerType.PAGES) {
      return `features/${fromLayerInfo.feature} → ${toLayerInfo.layer}`;
    }
    return `${fromLayerInfo.layer} → ${toLayerInfo.layer}`;
  }
  private incrementViolationCount(fromLayerInfo: LayerInfo, subFeatureKey?: string): void {
    if (fromLayerInfo.layer === LayerType.FEATURE && fromLayerInfo.feature) {
      this.featureStats.get(fromLayerInfo.feature)!.violations++;
      if (subFeatureKey) {
        this.subFeatureStats.get(subFeatureKey)!.violations++;
      }
    } else if (this.layerStats.has(fromLayerInfo.layer)) {
      this.layerStats.get(fromLayerInfo.layer)!.violations++;
    }
  }
  private recordViolation(
    fromLayerInfo: LayerInfo,
    toLayerInfo: LayerInfo,
    filePath: string,
    line: number,
    importPath: string,
    subFeatureKey?: string,
  ): void {
    const violationType = this.getViolationType(fromLayerInfo, toLayerInfo);
    this.violations.push({
      filePath: path.relative(this.projectRoot, filePath),
      line,
      importStatement: importPath,
      violationType,
    });
    this.incrementViolationCount(fromLayerInfo, subFeatureKey);
  }
  private recordPagePlacementViolation(filePath: string): void {
    this.violations.push({
      filePath: path.relative(this.projectRoot, filePath),
      line: 1,
      importStatement: "(file placement)",
      violationType: "pages logic file placement",
    });
    this.incrementViolationCount({ layer: LayerType.PAGES });
  }
  private recordRawTanstackQueryHookViolation(
    filePath: string,
    line: number,
    hookName: string,
    fromLayerInfo: LayerInfo,
    subFeatureKey: string | undefined,
  ): void {
    this.violations.push({
      filePath: path.relative(this.projectRoot, filePath),
      line,
      importStatement: `${hookName} from @tanstack/react-query`,
      violationType: "raw TanStack query hook boundary",
    });
    this.incrementViolationCount(fromLayerInfo, subFeatureKey);
  }
  private async processImport(
    fromLayerInfo: LayerInfo,
    line: number,
    importPath: string,
    filePath: string,
    subFeatureKey: string | undefined,
    fromSubFeature: SubFeatureInfo | null,
    crossLayer: string | null,
    specifiers: { named: string[]; defaults: boolean; namespace: boolean; isReExportAll: boolean },
  ): Promise<void> {
    const toLayerInfo = getImportedLayerAndFeature(importPath, filePath, this.srcRoot, this.featuresDir);
    const toSubFeature = getSubFeatureInfoFromImportPath(importPath, filePath, this.srcRoot);
    const sharedUsageSource =
      crossLayer && toSubFeature
        ? { feature: toSubFeature.feature, subFeature: `${toSubFeature.feature}:cross:${crossLayer}` }
        : fromSubFeature;
    const sharedExports = await getSharedExportedNames(importPath, filePath, this.srcRoot, this.sharedExportIndex);
    const symbols = mapSharedSymbols(sharedExports, specifiers);
    recordSharedUsage(this.sharedUsage, sharedUsageSource, toSubFeature, symbols);
    this.updateDependencyCount(fromLayerInfo, toLayerInfo.layer, subFeatureKey);
    const appCompositionImport =
      fromLayerInfo.layer === LayerType.UNKNOWN &&
      toLayerInfo.layer === LayerType.FEATURE &&
      isApplicationCompositionRoot(filePath, this.srcRoot);
    if (isViolation(fromLayerInfo, toLayerInfo) && !appCompositionImport) {
      this.recordViolation(fromLayerInfo, toLayerInfo, filePath, line, importPath, subFeatureKey);
    }
  }
  private async analyzeFileContent(
    filePath: string,
    fromLayerInfo: LayerInfo,
    subFeatureKey: string | undefined,
    fromSubFeature: SubFeatureInfo | null,
    crossLayer: string | null,
    content: string,
  ): Promise<void> {
    const loc = countLinesOfCode(content);
    this.updateLinesOfCode(fromLayerInfo, loc, subFeatureKey);
    const ast = parse(content, {
      loc: true,
      range: true,
      jsx: true,
      errorOnUnknownASTType: false,
      errorOnTypeScriptSyntacticAndSemanticIssues: false,
      filePath: filePath,
    });
    const relativePath = toPosixPath(path.relative(this.srcRoot, filePath));
    if (!RAW_TANSTACK_QUERY_HOOK_OWNERS.has(relativePath)) {
      for (const use of extractRawTanstackQueryHookUses(ast)) {
        this.recordRawTanstackQueryHookViolation(filePath, use.line, use.hookName, fromLayerInfo, subFeatureKey);
      }
    }
    const imports = extractImportsFromAST(ast);
    for (const { line, importPath, specifiers } of imports) {
      await this.processImport(
        fromLayerInfo,
        line,
        importPath,
        filePath,
        subFeatureKey,
        fromSubFeature,
        crossLayer,
        specifiers,
      );
    }
  }
  private async checkFile(filePath: string): Promise<void> {
    if (filePath.includes(".test.") || filePath.includes(".spec.")) {
      return;
    }
    const fromLayerInfo = getLayerAndFeatureFromPath(filePath, this.srcRoot);
    const content = await fs.readFile(filePath, "utf-8");
    if (fromLayerInfo.layer === LayerType.PAGES && isDisallowedPageLogicFile(filePath, this.srcRoot, content)) {
      this.recordPagePlacementViolation(filePath);
    }
    const subFeatureInfo = getSubFeatureInfoFromFilePath(filePath, this.srcRoot);
    const subFeatureKey = subFeatureInfo ? toSubFeatureKey(subFeatureInfo) : undefined;
    if (subFeatureInfo) {
      this.initializeSubFeatureStats(subFeatureInfo.feature, subFeatureInfo.subFeature);
    }
    this.incrementFileCount(fromLayerInfo, subFeatureKey);
    const featureArea = getFeatureAreaFromFilePath(filePath, this.srcRoot);
    const pageFeature = getFeatureFromPagesPath(filePath, this.srcRoot);
    const crossLayer = isCrossCuttingPath(filePath, this.srcRoot);
    const sharedUsageSource = subFeatureInfo
      ? { feature: subFeatureInfo.feature, subFeature: `${subFeatureInfo.feature}:${subFeatureInfo.subFeature}` }
      : featureArea?.feature
        ? { feature: featureArea.feature, subFeature: `${featureArea.feature}:core:${featureArea.area}` }
        : pageFeature
          ? { feature: pageFeature, subFeature: `${pageFeature}:core:pages` }
          : null;
    try {
      await this.analyzeFileContent(filePath, fromLayerInfo, subFeatureKey, sharedUsageSource, crossLayer, content);
    } catch (error) {
      console.warn(`Failed to parse ${path.relative(this.projectRoot, filePath)}:`, error);
    }
  }
  async checkAllFiles(): Promise<void> {
    const filesToCheck = await collectFilesToCheck(this.srcRoot);
    for (const file of filesToCheck) {
      await this.checkFile(file);
    }
    this.sharedExportsByFeature = await collectSharedExportsByFeature(
      this.srcRoot,
      this.featuresDir,
      this.sharedExportIndex,
    );
    applySharedUsageViolations(
      this.subFeatureStats,
      this.sharedUsage,
      this.sharedExportsByFeature,
      this.violations,
      (feature) => {
        this.incrementViolationCount({ layer: LayerType.FEATURE, feature });
      },
    );
  }
  get hasViolations(): boolean {
    return this.violations.length > 0;
  }
  getViolations(): DependencyViolation[] {
    return this.violations;
  }
  getFeatureStats(): Map<string, FeatureStatistics> {
    return this.featureStats;
  }
  getSubFeatureStats(): Map<string, SubFeatureStatistics> {
    return this.subFeatureStats;
  }
  getSharedUsageStats(): SharedUsageStats[] {
    return buildSharedUsageStatsWithKinds(this.sharedUsage, this.sharedExportsByFeature);
  }
  getLayerStats(): Map<LayerType, LayerStatistics> {
    return this.layerStats;
  }
}
