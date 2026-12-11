import fsp from "node:fs/promises";
import path from "node:path";
import { collectRepositoryFiles } from "../../../lib/repository-files";

export const listFiles = (rootDir: string, relativeRoots: readonly string[]): string[] =>
  collectRepositoryFiles(
    relativeRoots.map((relativeRoot) => path.join(rootDir, relativeRoot)),
    { extensions: [".tsx"] },
  );

export const toRelativePath = (rootDir: string, filePath: string): string =>
  path.relative(rootDir, filePath).replaceAll(path.sep, "/");

export const lineNumberOf = (content: string, index: number): number => content.slice(0, index).split("\n").length;

export const listFilesAsync = async (rootDir: string, relativeRoot: string): Promise<string[]> => {
  const files: string[] = [];

  const walk = async (dir: string): Promise<void> => {
    for (const entry of await fsp.readdir(dir, { withFileTypes: true })) {
      const fullPath = path.join(dir, entry.name);
      if (entry.isDirectory()) {
        await walk(fullPath);
      } else if (entry.isFile()) {
        files.push(fullPath);
      }
    }
  };

  await walk(path.join(rootDir, relativeRoot));
  return files;
};
