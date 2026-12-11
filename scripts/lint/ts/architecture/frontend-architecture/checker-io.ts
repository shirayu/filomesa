import fs from "node:fs/promises";
import path from "node:path";
import { pathExists } from "./utils.js";

async function walkDir(dir: string, files: string[]): Promise<void> {
  try {
    const entries = await fs.readdir(dir, { withFileTypes: true });
    for (const entry of entries) {
      const fullPath = path.join(dir, entry.name);
      if (entry.isDirectory()) {
        await walkDir(fullPath, files);
        // regex: justified - parses repository source for repository analysis or contract tooling
      } else if (entry.isFile() && /\.(ts|tsx)$/.test(entry.name) && !entry.name.endsWith(".gen.ts")) {
        files.push(fullPath);
      }
    }
  } catch {
    // Ignore permission errors
  }
}

export async function collectFilesToCheck(srcRoot: string): Promise<string[]> {
  const allFiles: string[] = [];
  if (await pathExists(srcRoot)) {
    await walkDir(srcRoot, allFiles);
  }
  return [...new Set(allFiles)].filter((file) => !file.includes(".test.") && !file.includes(".spec."));
}
