import path from "node:path";
import type { DependencyCount, LayerInfo } from "./types.js";
import { isDependencyLayer, LAYER_MAP, LayerType } from "./types.js";

export function getLayerAndFeatureFromPath(filePath: string, srcRoot: string): LayerInfo {
  const relativePath = path.relative(srcRoot, filePath);
  const parts = relativePath.split(path.sep);

  if (parts.length < 1) {
    return { layer: LayerType.UNKNOWN };
  }

  const firstPart = parts[0];

  if (firstPart === "features" && parts.length >= 2) {
    return { layer: LayerType.FEATURE, feature: parts[1] };
  }

  if (firstPart in LAYER_MAP) {
    return { layer: LAYER_MAP[firstPart] };
  }

  return { layer: LayerType.UNKNOWN };
}

function parseAliasImport(importPath: string): LayerInfo {
  const resolvedPath = importPath.substring(2);
  const parts = resolvedPath.split("/");

  if (parts.length < 1) {
    return { layer: LayerType.UNKNOWN };
  }

  const firstPart = parts[0];

  if (firstPart === "features" && parts.length >= 2) {
    return { layer: LayerType.FEATURE, feature: parts[1] };
  }

  if (firstPart in LAYER_MAP) {
    return { layer: LAYER_MAP[firstPart] };
  }

  return { layer: LayerType.UNKNOWN };
}

function resolveRelativeImportWithinFeature(
  resolved: string,
  currentFeatureDir: string,
  currentFeature: string,
): LayerInfo | null {
  const relToFeature = path.relative(currentFeatureDir, resolved);
  if (!relToFeature.startsWith("..")) {
    return { layer: LayerType.FEATURE, feature: currentFeature };
  }
  return null;
}

function resolveRelativeImportToSrc(resolved: string, srcRoot: string): LayerInfo {
  const relToSrc = path.relative(srcRoot, resolved);
  const parts = relToSrc.split(path.sep);

  if (parts.length < 1) {
    return { layer: LayerType.UNKNOWN };
  }

  const firstPart = parts[0];

  if (firstPart === "features" && parts.length >= 2) {
    return { layer: LayerType.FEATURE, feature: parts[1] };
  }

  if (firstPart in LAYER_MAP) {
    return { layer: LAYER_MAP[firstPart] };
  }

  return { layer: LayerType.UNKNOWN };
}

function parseRelativeImportFromFeature(
  importPath: string,
  currentFile: string,
  srcRoot: string,
  featuresDir: string,
  currentFeature: string,
): LayerInfo {
  const currentFeatureDir = path.join(featuresDir, currentFeature);
  const currentDir = path.dirname(currentFile);
  const resolved = path.resolve(currentDir, importPath);

  const withinFeature = resolveRelativeImportWithinFeature(resolved, currentFeatureDir, currentFeature);
  if (withinFeature) {
    return withinFeature;
  }

  return resolveRelativeImportToSrc(resolved, srcRoot);
}

function parseRelativeImport(importPath: string, currentFile: string, srcRoot: string, featuresDir: string): LayerInfo {
  const currentLayer = getLayerAndFeatureFromPath(currentFile, srcRoot);
  const resolved = path.resolve(path.dirname(currentFile), importPath);

  if (currentLayer.layer === LayerType.FEATURE && currentLayer.feature) {
    return parseRelativeImportFromFeature(importPath, currentFile, srcRoot, featuresDir, currentLayer.feature);
  }

  return resolveRelativeImportToSrc(resolved, srcRoot);
}

export function getImportedLayerAndFeature(
  importPath: string,
  currentFile: string,
  srcRoot: string,
  featuresDir: string,
): LayerInfo {
  if (importPath.startsWith("@/")) {
    return parseAliasImport(importPath);
  }

  if (importPath.startsWith(".")) {
    return parseRelativeImport(importPath, currentFile, srcRoot, featuresDir);
  }

  if (!importPath.startsWith(".") && !importPath.startsWith("@/")) {
    return { layer: LayerType.EXTERNAL };
  }

  return { layer: LayerType.UNKNOWN };
}

export function isViolation(from: LayerInfo, to: LayerInfo): boolean {
  if (to.layer === LayerType.EXTERNAL || to.layer === LayerType.UNKNOWN) {
    return false;
  }

  if (from.layer === LayerType.UNKNOWN) {
    return to.layer === LayerType.FEATURE;
  }

  if (from.layer === LayerType.FEATURE) {
    if (to.layer === LayerType.FEATURE) {
      if (from.feature === to.feature) {
        return false;
      }
      return true;
    }

    if (to.layer === LayerType.PAGES) {
      return true;
    }

    const allowedLayers = [
      LayerType.HOOKS,
      LayerType.COMPONENTS,
      LayerType.UTILS,
      LayerType.TYPES,
      LayerType.CONSTANTS,
      LayerType.LIB,
      LayerType.LOCALES,
      LayerType.TEST,
      LayerType.EXTERNAL,
    ];
    return !allowedLayers.includes(to.layer);
  }

  if (to.layer === LayerType.FEATURE) {
    return from.layer !== LayerType.PAGES && from.layer !== LayerType.TEST;
  }

  return false;
}

export function incrementDependencyCount(count: DependencyCount, layer: LayerType): void {
  if (isDependencyLayer(layer)) {
    count[layer]++;
  }
}
