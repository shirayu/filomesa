export enum LayerType {
  FEATURE = "feature",
  HOOKS = "hooks",
  COMPONENTS = "components",
  UTILS = "utils",
  TYPES = "types",
  PAGES = "pages",
  CONSTANTS = "constants",
  LIB = "lib",
  LOCALES = "locales",
  TEST = "test",
  EXTERNAL = "external",
  UNKNOWN = "unknown",
}

export interface DependencyViolation {
  filePath: string;
  line: number;
  importStatement: string;
  violationType: string;
}

export interface DependencyCount {
  feature: number;
  hooks: number;
  components: number;
  utils: number;
  types: number;
  pages: number;
  constants: number;
  lib: number;
  locales: number;
  test: number;
  external: number;
}

export const isDependencyLayer = (layer: LayerType | keyof DependencyCount): layer is keyof DependencyCount =>
  layer !== LayerType.UNKNOWN;

export interface FeatureStatistics {
  name: string;
  files: number;
  linesOfCode: number;
  violations: number;
  dependencies: DependencyCount;
}

export interface SubFeatureStatistics {
  feature: string;
  name: string;
  files: number;
  linesOfCode: number;
  violations: number;
  dependencies: DependencyCount;
}

export interface SharedUsageStats {
  feature: string;
  symbol: string;
  kind: string;
  subfeatures: string[];
}

export interface LayerStatistics {
  files: number;
  linesOfCode: number;
  violations: number;
  dependencies: DependencyCount;
}

export interface LayerInfo {
  layer: LayerType;
  feature?: string;
}

export const LAYER_MAP: Record<string, LayerType> = {
  hooks: LayerType.HOOKS,
  components: LayerType.COMPONENTS,
  utils: LayerType.UTILS,
  types: LayerType.TYPES,
  pages: LayerType.PAGES,
  constants: LayerType.CONSTANTS,
  lib: LayerType.LIB,
  locales: LayerType.LOCALES,
  test: LayerType.TEST,
};

export const CROSS_CUTTING_LAYERS = [
  LayerType.HOOKS,
  LayerType.COMPONENTS,
  LayerType.UTILS,
  LayerType.TYPES,
  LayerType.PAGES,
  LayerType.CONSTANTS,
  LayerType.LIB,
];
