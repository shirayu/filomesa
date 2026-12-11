import fs from "node:fs/promises";
import type { DependencyCount, LayerStatistics } from "./types.js";

export function createEmptyDependencyCount(): DependencyCount {
  return {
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
  };
}

export function createEmptyLayerStats(): LayerStatistics {
  return {
    files: 0,
    linesOfCode: 0,
    violations: 0,
    dependencies: createEmptyDependencyCount(),
  };
}

export function countLinesOfCode(content: string): number {
  const lines = content.split("\n");
  let loc = 0;
  let inBlockComment = false;

  for (const line of lines) {
    const trimmed = line.trim();

    if (trimmed.includes("/*")) {
      inBlockComment = true;
    }
    if (trimmed.includes("*/")) {
      inBlockComment = false;
      continue;
    }

    if (!inBlockComment && trimmed && !trimmed.startsWith("//")) {
      loc++;
    }
  }

  return loc;
}

export async function pathExists(p: string): Promise<boolean> {
  try {
    await fs.access(p);
    return true;
  } catch {
    return false;
  }
}

export { extractImportsFromAST } from "./ast-utils.js";
export {
  getImportedLayerAndFeature,
  getLayerAndFeatureFromPath,
  incrementDependencyCount,
  isViolation,
} from "./layer-utils.js";
