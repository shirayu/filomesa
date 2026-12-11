import { describe, expect, it } from "vitest";
import {
  applySharedUsageViolations,
  buildSharedUsageStatsWithKinds,
  incrementFeatureViolation,
} from "./checker-helpers.js";
import type { DependencyCount, DependencyViolation, SubFeatureStatistics } from "./types.js";

const emptyDependencyCount = (): DependencyCount => ({
  feature: 0,
  hooks: 0,
  components: 0,
  utils: 0,
  types: 0,
  pages: 0,
  constants: 0,
  lib: 0,
  locales: 0,
  test: 0,
  external: 0,
});

const subFeatureStat = (feature: string, name: string): SubFeatureStatistics => ({
  feature,
  name,
  files: 1,
  linesOfCode: 10,
  violations: 0,
  dependencies: emptyDependencyCount(),
});

describe("applySharedUsageViolations", () => {
  it("adds violations for shared exports with fewer than two internal usages", () => {
    const subFeatureStats = new Map<string, SubFeatureStatistics>([
      ["chat/shared", subFeatureStat("chat", "shared")],
      ["chat/composer", subFeatureStat("chat", "composer")],
    ]);
    const sharedExportsByFeature = new Map([["chat", new Map([["useSharedThing", "function"]])]]);
    const sharedUsage = new Map([
      [
        "chat",
        new Map([
          ["useSharedThing", new Set(["chat:composer:Composer", "chat:cross:Toolbar", "profile:composer:External"])],
        ]),
      ],
    ]);
    const violations: DependencyViolation[] = [];
    const featureViolations = new Map([["chat", { violations: 0 }]]);

    applySharedUsageViolations(subFeatureStats, sharedUsage, sharedExportsByFeature, violations, (feature) =>
      incrementFeatureViolation(feature, featureViolations),
    );

    expect(violations).toEqual([
      expect.objectContaining({
        filePath: "__shared_usage__",
        importStatement: 'shared export "useSharedThing" internal usage 1 (< 2)',
        violationType: "shared export usage (requires internal >= 2)",
      }),
    ]);
    expect(subFeatureStats.get("chat/shared")?.violations).toBe(1);
    expect(featureViolations.get("chat")?.violations).toBe(1);
  });

  it("counts core and same-feature usages as internal and skips exports used internally twice", () => {
    const subFeatureStats = new Map<string, SubFeatureStatistics>([["chat/shared", subFeatureStat("chat", "shared")]]);
    const sharedExportsByFeature = new Map([
      [
        "chat",
        new Map([
          ["wellUsed", "function"],
          ["unusedExport", "const"],
        ]),
      ],
    ]);
    const sharedUsage = new Map([
      ["chat", new Map([["wellUsed", new Set(["chat:core:Message", "chat:composer:Composer", "chat:cross:Toolbar"])]])],
    ]);
    const violations: DependencyViolation[] = [];

    applySharedUsageViolations(subFeatureStats, sharedUsage, sharedExportsByFeature, violations, () => {});

    expect(violations.map((violation) => violation.importStatement)).toEqual([
      'shared export "unusedExport" internal usage 0 (< 2)',
    ]);
    expect(subFeatureStats.get("chat/shared")?.violations).toBe(1);
  });
});

describe("buildSharedUsageStatsWithKinds", () => {
  it("adds kinds for used exports, includes unused exported symbols, and sorts by feature then symbol", () => {
    const sharedUsage = new Map([
      ["workflow", new Map([["zeta", new Set(["workflow:builder:Form"])]])],
      ["chat", new Map([["alpha", new Set(["chat:composer:Composer"])]])],
    ]);
    const sharedExportsByFeature = new Map([
      [
        "chat",
        new Map([
          ["unused", "const"],
          ["alpha", "function"],
        ]),
      ],
      ["workflow", new Map([["zeta", "type"]])],
    ]);

    const stats = buildSharedUsageStatsWithKinds(sharedUsage, sharedExportsByFeature);

    expect(stats).toEqual([
      { feature: "chat", symbol: "alpha", kind: "function", subfeatures: ["chat:composer:Composer"] },
      { feature: "chat", symbol: "unused", kind: "const", subfeatures: [] },
      { feature: "workflow", symbol: "zeta", kind: "type", subfeatures: ["workflow:builder:Form"] },
    ]);
  });
});

describe("incrementFeatureViolation", () => {
  it("does nothing when the feature has no stats entry", () => {
    const featureStats = new Map([["chat", { violations: 1 }]]);

    incrementFeatureViolation("missing", featureStats);

    expect(featureStats.get("chat")?.violations).toBe(1);
  });
});
