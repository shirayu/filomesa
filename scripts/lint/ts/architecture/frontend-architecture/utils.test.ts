import path from "node:path";
import { describe, expect, it } from "vitest";
import { LayerType } from "./types.js";
import { getImportedLayerAndFeature, getLayerAndFeatureFromPath, isViolation } from "./utils.js";

describe("frontend architecture utils", () => {
  const srcRoot = path.join(path.sep, "repo", "frontend", "src");
  const featuresDir = path.join(srcRoot, "features");

  it("identifies layers from file paths and imports", () => {
    const featureFile = path.join(srcRoot, "features", "gamma", "utils", "helper.ts");
    const hooksFile = path.join(srcRoot, "hooks", "use-app.ts");

    expect(getLayerAndFeatureFromPath(featureFile, srcRoot)).toEqual({
      layer: LayerType.FEATURE,
      feature: "gamma",
    });
    expect(getLayerAndFeatureFromPath(hooksFile, srcRoot)).toEqual({
      layer: LayerType.HOOKS,
    });

    const fromFile = path.join(srcRoot, "features", "alpha", "components", "Comp.tsx");

    const aliasFeature = getImportedLayerAndFeature("@/features/beta/utils/helper", fromFile, srcRoot, featuresDir);
    expect(aliasFeature).toEqual({ layer: LayerType.FEATURE, feature: "beta" });

    const aliasHooks = getImportedLayerAndFeature("@/hooks/useShared", fromFile, srcRoot, featuresDir);
    expect(aliasHooks).toEqual({ layer: LayerType.HOOKS });

    const relativeSameFeature = getImportedLayerAndFeature("./local", fromFile, srcRoot, featuresDir);
    expect(relativeSameFeature).toEqual({ layer: LayerType.FEATURE, feature: "alpha" });
  });

  it("resolves relative imports across feature subdirectories and flags violations", () => {
    const fooFile = path.join(featuresDir, "chat", "components", "Foo.tsx");
    const withinFeature = getImportedLayerAndFeature("../hooks/useFoo", fooFile, srcRoot, featuresDir);
    expect(withinFeature).toEqual({ layer: LayerType.FEATURE, feature: "chat" });

    const otherFeature = getImportedLayerAndFeature("../../profile/hooks/useProfile", fooFile, srcRoot, featuresDir);
    expect(otherFeature).toEqual({ layer: LayerType.FEATURE, feature: "profile" });

    const pageLayer = getImportedLayerAndFeature("../../../pages/HomePage", fooFile, srcRoot, featuresDir);
    expect(pageLayer).toEqual({ layer: LayerType.PAGES });

    const chatLayer = { layer: LayerType.FEATURE, feature: "chat" } as const;
    expect(isViolation(chatLayer, withinFeature)).toBe(false);
    expect(isViolation(chatLayer, otherFeature)).toBe(true);
    expect(isViolation(chatLayer, pageLayer)).toBe(true);
  });

  it("allows feature self-imports while flagging cross-feature and page imports", () => {
    const featureOrigin = { layer: LayerType.FEATURE, feature: "alpha" } as const;

    expect(isViolation(featureOrigin, { layer: LayerType.FEATURE, feature: "alpha" })).toBe(false);
    expect(isViolation(featureOrigin, { layer: LayerType.FEATURE, feature: "beta" })).toBe(true);
    expect(isViolation(featureOrigin, { layer: LayerType.PAGES })).toBe(true);
    expect(isViolation({ layer: LayerType.HOOKS }, { layer: LayerType.FEATURE, feature: "alpha" })).toBe(true);
    expect(isViolation({ layer: LayerType.UNKNOWN }, { layer: LayerType.FEATURE, feature: "alpha" })).toBe(true);
    expect(isViolation({ layer: LayerType.PAGES }, { layer: LayerType.FEATURE, feature: "alpha" })).toBe(false);
    expect(isViolation({ layer: LayerType.TEST }, { layer: LayerType.FEATURE, feature: "alpha" })).toBe(false);
  });
});
