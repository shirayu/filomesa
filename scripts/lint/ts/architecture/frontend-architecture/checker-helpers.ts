import { buildSharedUsageStats } from "./shared-usage.js";
import type { DependencyViolation, SharedUsageStats, SubFeatureStatistics } from "./types.js";
import { LayerType } from "./types.js";

function addSharedUsageViolation(
  violations: DependencyViolation[],
  feature: string,
  message: string,
  violationType: string,
  incrementViolation: (feature: string) => void,
): void {
  violations.push({
    filePath: "__shared_usage__",
    line: 1,
    importStatement: message,
    violationType,
  });
  incrementViolation(feature);
}

function isInternalUsage(feature: string, subfeature: string): boolean {
  if (subfeature.startsWith(`${feature}:core:`)) {
    return true;
  }
  if (subfeature.startsWith(`${feature}:cross:`)) {
    return false;
  }
  return subfeature.startsWith(`${feature}:`);
}

function countInternalUsage(feature: string, subfeatures: Set<string>): number {
  let count = 0;
  for (const sub of subfeatures) {
    if (isInternalUsage(feature, sub)) {
      count++;
    }
  }
  return count;
}

function buildSharedExportUsage(
  sharedUsage: Map<string, Map<string, Set<string>>>,
  sharedExportsByFeature: Map<string, Map<string, string>>,
): Map<string, Map<string, number>> {
  const usageByFeature = new Map<string, Map<string, number>>();

  for (const [feature, exports] of sharedExportsByFeature) {
    const usageMap = new Map<string, number>();
    const usageSymbols = sharedUsage.get(feature) ?? new Map<string, Set<string>>();
    for (const symbol of exports.keys()) {
      const subfeatures = usageSymbols.get(symbol) ?? new Set<string>();
      usageMap.set(symbol, countInternalUsage(feature, subfeatures));
    }
    usageByFeature.set(feature, usageMap);
  }

  for (const [feature, symbols] of sharedUsage) {
    if (!usageByFeature.has(feature)) {
      usageByFeature.set(feature, new Map());
    }
    const usageMap = usageByFeature.get(feature)!;
    for (const [symbol, subfeatures] of symbols) {
      if (!usageMap.has(symbol)) {
        usageMap.set(symbol, countInternalUsage(feature, subfeatures));
      }
    }
  }

  return usageByFeature;
}

function applySharedExportUsageViolations(
  subFeatureStats: Map<string, SubFeatureStatistics>,
  sharedUsage: Map<string, Map<string, Set<string>>>,
  sharedExportsByFeature: Map<string, Map<string, string>>,
  violations: DependencyViolation[],
  incrementViolation: (feature: string) => void,
): void {
  const usageByFeature = buildSharedExportUsage(sharedUsage, sharedExportsByFeature);
  for (const [key] of subFeatureStats) {
    const [feature, subFeature] = key.split("/");
    if (subFeature !== "shared") {
      continue;
    }
    const usageMap = usageByFeature.get(feature);
    if (!usageMap || usageMap.size === 0) {
      continue;
    }
    let violationsAdded = 0;
    for (const [symbol, internalCount] of usageMap) {
      if (internalCount >= 2) {
        continue;
      }
      addSharedUsageViolation(
        violations,
        feature,
        `shared export "${symbol}" internal usage ${internalCount} (< 2)`,
        "shared export usage (requires internal >= 2)",
        incrementViolation,
      );
      violationsAdded++;
    }
    if (violationsAdded > 0) {
      subFeatureStats.get(key)!.violations += violationsAdded;
    }
  }
}

export function applySharedUsageViolations(
  subFeatureStats: Map<string, SubFeatureStatistics>,
  sharedUsage: Map<string, Map<string, Set<string>>>,
  sharedExportsByFeature: Map<string, Map<string, string>>,
  violations: DependencyViolation[],
  incrementViolation: (feature: string) => void,
): void {
  applySharedExportUsageViolations(
    subFeatureStats,
    sharedUsage,
    sharedExportsByFeature,
    violations,
    incrementViolation,
  );
}

export function buildSharedUsageStatsWithKinds(
  sharedUsage: Map<string, Map<string, Set<string>>>,
  sharedExportsByFeature: Map<string, Map<string, string>>,
): SharedUsageStats[] {
  const stats = buildSharedUsageStats(sharedUsage);
  const seen = new Set(stats.map((entry) => `${entry.feature}:${entry.symbol}`));
  for (const entry of stats) {
    const kind = sharedExportsByFeature.get(entry.feature)?.get(entry.symbol);
    if (kind) {
      entry.kind = kind;
    }
  }
  for (const [feature, exports] of sharedExportsByFeature) {
    for (const [symbol, kind] of exports) {
      const key = `${feature}:${symbol}`;
      if (!seen.has(key)) {
        stats.push({ feature, symbol, kind, subfeatures: [] });
        seen.add(key);
      }
    }
  }
  return stats.sort((a, b) => {
    const featureCompare = a.feature.localeCompare(b.feature);
    if (featureCompare !== 0) {
      return featureCompare;
    }
    return a.symbol.localeCompare(b.symbol);
  });
}

export function incrementFeatureViolation(feature: string, featureStats: Map<string, { violations: number }>): void {
  const stats = featureStats.get(feature);
  if (stats) {
    stats.violations++;
  }
}

export function createFeatureViolationLayer(): LayerType {
  return LayerType.FEATURE;
}
