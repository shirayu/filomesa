import fs from "node:fs/promises";
import path from "node:path";
import { buildExportsForFile } from "./core.js";
import type { ExportIndex } from "./types.js";

const FILE_EXTENSIONS = [".ts", ".tsx"];

function isSourceFile(name: string): boolean {
  return FILE_EXTENSIONS.some((ext) => name.endsWith(ext));
}

async function applyFileExports(
  filePath: string,
  srcRoot: string,
  exportIndex: ExportIndex,
  exported: Map<string, string>,
): Promise<void> {
  const fileExports = await buildExportsForFile(filePath, srcRoot, exportIndex, new Set());
  for (const [name, kind] of fileExports) {
    if (!exported.has(name)) {
      exported.set(name, kind);
    }
  }
}

async function collectSharedExportsForFeature(
  sharedDir: string,
  srcRoot: string,
  exportIndex: ExportIndex,
): Promise<Map<string, string>> {
  const exported = new Map<string, string>();
  const stack = [sharedDir];
  while (stack.length > 0) {
    const dir = stack.pop()!;
    const entries = await fs.readdir(dir, { withFileTypes: true }).catch(() => []);
    for (const item of entries) {
      const fullPath = path.join(dir, item.name);
      if (item.isDirectory()) {
        stack.push(fullPath);
        continue;
      }
      if (!isSourceFile(item.name)) {
        continue;
      }
      await applyFileExports(fullPath, srcRoot, exportIndex, exported);
    }
  }
  return exported;
}

async function listFeatureDirectories(featuresDir: string): Promise<string[]> {
  const entries = await fs.readdir(featuresDir, { withFileTypes: true }).catch(() => []);
  return entries.filter((entry) => entry.isDirectory()).map((entry) => entry.name);
}

export async function collectSharedExportsByFeature(
  srcRoot: string,
  featuresDir: string,
  exportIndex: ExportIndex,
): Promise<Map<string, Map<string, string>>> {
  const result = new Map<string, Map<string, string>>();
  const features = await listFeatureDirectories(featuresDir);
  for (const feature of features) {
    const sharedDir = path.join(featuresDir, feature, "shared");
    try {
      await fs.access(sharedDir);
    } catch {
      continue;
    }
    const exported = await collectSharedExportsForFeature(sharedDir, srcRoot, exportIndex);
    result.set(feature, exported);
  }
  return result;
}
