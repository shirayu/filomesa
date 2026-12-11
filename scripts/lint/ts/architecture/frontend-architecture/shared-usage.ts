import type { SubFeatureInfo } from "./subfeature-utils.js";
import type { SharedUsageStats } from "./types.js";

export type SharedUsageMap = Map<string, Map<string, Set<string>>>;

function ensureFeatureMap(sharedUsage: SharedUsageMap, feature: string): Map<string, Set<string>> {
  if (!sharedUsage.has(feature)) {
    sharedUsage.set(feature, new Map());
  }
  return sharedUsage.get(feature)!;
}

export function recordSharedUsage(
  sharedUsage: SharedUsageMap,
  fromSubFeature: SubFeatureInfo | null,
  toSubFeature: SubFeatureInfo | null,
  symbols: string[],
): void {
  if (toSubFeature?.subFeature !== "shared") {
    return;
  }
  if (!fromSubFeature || fromSubFeature.feature !== toSubFeature.feature) {
    return;
  }
  if (fromSubFeature.subFeature === "shared") {
    return;
  }

  const featureMap = ensureFeatureMap(sharedUsage, toSubFeature.feature);
  for (const symbol of symbols) {
    if (!featureMap.has(symbol)) {
      featureMap.set(symbol, new Set());
    }
    featureMap.get(symbol)!.add(fromSubFeature.subFeature);
  }
}

export function mapSharedSymbols(
  sharedExports: string[] | null,
  specifiers: { named: string[]; defaults: boolean; namespace: boolean; isReExportAll: boolean },
): string[] {
  if (!sharedExports || sharedExports.length === 0) {
    if (specifiers.named.length > 0) {
      return specifiers.named;
    }
    if (specifiers.defaults) {
      return ["default"];
    }
    if (specifiers.namespace || specifiers.isReExportAll) {
      return ["*"];
    }
    return ["(side-effect)"];
  }

  const exportSet = new Set(sharedExports);
  if (specifiers.named.length > 0) {
    const matched = specifiers.named.filter((name) => exportSet.has(name));
    return matched.length > 0 ? matched : specifiers.named;
  }
  if (specifiers.defaults) {
    return ["default"];
  }
  if (specifiers.namespace || specifiers.isReExportAll) {
    return sharedExports.filter((name) => name !== "default");
  }
  return ["(side-effect)"];
}

export function countSharedSubfeatures(sharedUsage: SharedUsageMap, feature: string): number {
  const featureUsage = sharedUsage.get(feature);
  if (!featureUsage) {
    return 0;
  }
  const subfeatureSet = new Set<string>();
  for (const users of featureUsage.values()) {
    for (const sub of users) {
      subfeatureSet.add(sub);
    }
  }
  return subfeatureSet.size;
}

export function buildSharedUsageStats(sharedUsage: SharedUsageMap): SharedUsageStats[] {
  const stats: SharedUsageStats[] = [];
  for (const [feature, symbols] of sharedUsage) {
    for (const [symbol, subfeatures] of symbols) {
      stats.push({ feature, symbol, kind: "unknown", subfeatures: Array.from(subfeatures).sort() });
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
