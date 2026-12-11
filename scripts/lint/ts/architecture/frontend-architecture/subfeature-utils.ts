import path from "node:path";

export const FEATURE_INTERNAL_DIRS = new Set([
  "components",
  "hooks",
  "services",
  "utils",
  "types",
  "constants",
  "lib",
  "locales",
  "test-utils",
]);

export type SubFeatureInfo = { feature: string; subFeature: string };

export function getSubFeatureInfoFromFilePath(filePath: string, srcRoot: string): SubFeatureInfo | null {
  const relativePath = path.relative(srcRoot, filePath);
  const parts = relativePath.split(path.sep);

  if (parts.length < 3 || parts[0] !== "features") {
    return null;
  }

  const feature = parts[1];
  const subFeature = parts[2];

  if (FEATURE_INTERNAL_DIRS.has(subFeature)) {
    return null;
  }

  return { feature, subFeature };
}

export function getFeatureAreaFromFilePath(
  filePath: string,
  srcRoot: string,
): { feature: string; area: string } | null {
  const relativePath = path.relative(srcRoot, filePath);
  const parts = relativePath.split(path.sep);

  if (parts.length < 3 || parts[0] !== "features") {
    return null;
  }

  const feature = parts[1];
  const area = parts[2];

  return { feature, area };
}

export function getFeatureFromPagesPath(filePath: string, srcRoot: string): string | null {
  const relativePath = path.relative(srcRoot, filePath);
  const parts = relativePath.split(path.sep);

  if (parts.length < 2 || parts[0] !== "pages") {
    return null;
  }

  const feature = parts[1];
  if (feature.startsWith("_")) {
    return null;
  }
  return feature;
}

export function isCrossCuttingPath(filePath: string, srcRoot: string): string | null {
  const relativePath = path.relative(srcRoot, filePath);
  const parts = relativePath.split(path.sep);

  if (parts.length < 1) {
    return null;
  }

  const first = parts[0];
  if (first === "components" || first === "hooks" || first === "utils" || first === "lib" || first === "types") {
    return first;
  }

  return null;
}

export function getSubFeatureInfoFromImportPath(
  importPath: string,
  currentFile: string,
  srcRoot: string,
): SubFeatureInfo | null {
  if (importPath.startsWith("@/")) {
    const resolved = path.join(srcRoot, importPath.substring(2));
    return getSubFeatureInfoFromFilePath(resolved, srcRoot);
  }

  if (importPath.startsWith(".")) {
    const resolved = path.resolve(path.dirname(currentFile), importPath);
    return getSubFeatureInfoFromFilePath(resolved, srcRoot);
  }

  return null;
}

export function toSubFeatureKey(info: SubFeatureInfo): string {
  return `${info.feature}/${info.subFeature}`;
}
