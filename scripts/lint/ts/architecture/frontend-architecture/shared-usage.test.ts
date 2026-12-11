import { describe, expect, it } from "vitest";
import { buildSharedUsageStats, mapSharedSymbols, recordSharedUsage, type SharedUsageMap } from "./shared-usage.js";
import type { SubFeatureInfo } from "./subfeature-utils.js";

function makeSharedTarget(feature: string): SubFeatureInfo {
  return { feature, subFeature: "shared" };
}

function makeNonSharedSub(feature: string, subFeature: string): SubFeatureInfo {
  return { feature, subFeature };
}

describe("recordSharedUsage", () => {
  it("records usage when from same feature and target is shared", () => {
    const sharedUsage: SharedUsageMap = new Map();
    recordSharedUsage(sharedUsage, makeNonSharedSub("chat", "alpha"), makeSharedTarget("chat"), ["sharedFn"]);
    expect(sharedUsage.get("chat")?.get("sharedFn")?.has("alpha")).toBe(true);
  });

  it("does not record when target is not shared", () => {
    const sharedUsage: SharedUsageMap = new Map();
    recordSharedUsage(sharedUsage, makeNonSharedSub("chat", "alpha"), makeNonSharedSub("chat", "beta"), ["fn"]);
    expect(sharedUsage.size).toBe(0);
  });

  it("does not record when from is null", () => {
    const sharedUsage: SharedUsageMap = new Map();
    recordSharedUsage(sharedUsage, null, makeSharedTarget("chat"), ["fn"]);
    expect(sharedUsage.size).toBe(0);
  });

  it("does not record when features differ", () => {
    const sharedUsage: SharedUsageMap = new Map();
    recordSharedUsage(sharedUsage, makeNonSharedSub("auth", "components"), makeSharedTarget("chat"), ["fn"]);
    expect(sharedUsage.size).toBe(0);
  });

  it("does not record when from is shared itself", () => {
    const sharedUsage: SharedUsageMap = new Map();
    recordSharedUsage(sharedUsage, makeSharedTarget("chat"), makeSharedTarget("chat"), ["fn"]);
    expect(sharedUsage.size).toBe(0);
  });

  it("accumulates multiple subfeatures for same symbol", () => {
    const sharedUsage: SharedUsageMap = new Map();
    recordSharedUsage(sharedUsage, makeNonSharedSub("chat", "alpha"), makeSharedTarget("chat"), ["fn"]);
    recordSharedUsage(sharedUsage, makeNonSharedSub("chat", "beta"), makeSharedTarget("chat"), ["fn"]);
    expect(sharedUsage.get("chat")?.get("fn")?.size).toBe(2);
  });
});

describe("mapSharedSymbols", () => {
  it("returns named symbols when sharedExports is null", () => {
    const result = mapSharedSymbols(null, {
      named: ["foo", "bar"],
      defaults: false,
      namespace: false,
      isReExportAll: false,
    });
    expect(result).toEqual(["foo", "bar"]);
  });

  it("returns ['default'] for default import when sharedExports is null", () => {
    const result = mapSharedSymbols(null, { named: [], defaults: true, namespace: false, isReExportAll: false });
    expect(result).toEqual(["default"]);
  });

  it("returns ['*'] for namespace import when sharedExports is null", () => {
    const result = mapSharedSymbols(null, { named: [], defaults: false, namespace: true, isReExportAll: false });
    expect(result).toEqual(["*"]);
  });

  it("returns ['*'] for re-export all when sharedExports is null", () => {
    const result = mapSharedSymbols(null, { named: [], defaults: false, namespace: false, isReExportAll: true });
    expect(result).toEqual(["*"]);
  });

  it("returns ['(side-effect)'] when nothing matches and sharedExports is null", () => {
    const result = mapSharedSymbols(null, { named: [], defaults: false, namespace: false, isReExportAll: false });
    expect(result).toEqual(["(side-effect)"]);
  });

  it("filters named symbols to those in sharedExports", () => {
    const result = mapSharedSymbols(["foo", "bar"], {
      named: ["foo", "unknown"],
      defaults: false,
      namespace: false,
      isReExportAll: false,
    });
    expect(result).toEqual(["foo"]);
  });

  it("falls back to all named when none match sharedExports", () => {
    const result = mapSharedSymbols(["foo", "bar"], {
      named: ["notInExports"],
      defaults: false,
      namespace: false,
      isReExportAll: false,
    });
    expect(result).toEqual(["notInExports"]);
  });

  it("returns ['default'] for default import with sharedExports", () => {
    const result = mapSharedSymbols(["foo"], { named: [], defaults: true, namespace: false, isReExportAll: false });
    expect(result).toEqual(["default"]);
  });

  it("returns non-default sharedExports for namespace import", () => {
    const result = mapSharedSymbols(["foo", "default", "bar"], {
      named: [],
      defaults: false,
      namespace: true,
      isReExportAll: false,
    });
    expect(result).toEqual(["foo", "bar"]);
  });

  it("returns ['(side-effect)'] when sharedExports is empty and nothing matches", () => {
    const result = mapSharedSymbols([], { named: [], defaults: false, namespace: false, isReExportAll: false });
    expect(result).toEqual(["(side-effect)"]);
  });
});

describe("buildSharedUsageStats", () => {
  it("returns empty array for empty map", () => {
    expect(buildSharedUsageStats(new Map())).toEqual([]);
  });

  it("returns one entry per symbol", () => {
    const sharedUsage: SharedUsageMap = new Map();
    recordSharedUsage(sharedUsage, makeNonSharedSub("chat", "alpha"), makeSharedTarget("chat"), ["fn1"]);
    const stats = buildSharedUsageStats(sharedUsage);
    expect(stats).toHaveLength(1);
    expect(stats[0].feature).toBe("chat");
    expect(stats[0].symbol).toBe("fn1");
  });

  it("sorts by feature then by symbol", () => {
    const sharedUsage: SharedUsageMap = new Map();
    recordSharedUsage(sharedUsage, makeNonSharedSub("chat", "a"), makeSharedTarget("chat"), ["z_fn"]);
    recordSharedUsage(sharedUsage, makeNonSharedSub("auth", "a"), makeSharedTarget("auth"), ["a_fn"]);
    recordSharedUsage(sharedUsage, makeNonSharedSub("chat", "a"), makeSharedTarget("chat"), ["a_fn"]);
    const stats = buildSharedUsageStats(sharedUsage);
    expect(stats[0].feature).toBe("auth");
    expect(stats[1].feature).toBe("chat");
    expect(stats[1].symbol).toBe("a_fn");
    expect(stats[2].symbol).toBe("z_fn");
  });

  it("includes subfeatures in sorted order", () => {
    const sharedUsage: SharedUsageMap = new Map();
    recordSharedUsage(sharedUsage, makeNonSharedSub("chat", "beta"), makeSharedTarget("chat"), ["fn"]);
    recordSharedUsage(sharedUsage, makeNonSharedSub("chat", "alpha"), makeSharedTarget("chat"), ["fn"]);
    const stats = buildSharedUsageStats(sharedUsage);
    expect(stats[0].subfeatures).toEqual(["alpha", "beta"]);
  });
});
