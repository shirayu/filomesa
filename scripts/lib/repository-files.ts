import fs from "node:fs";
import path from "node:path";

export const STANDARD_EXCLUDED_DIRECTORIES: readonly string[] = [".git", "node_modules", "dist", "coverage", "build"];

export type RepositoryFileCollectionOptions = {
  readonly additionalExcludedDirectories?: readonly string[];
  readonly extensions?: readonly string[];
  readonly includeFile?: (filePath: string) => boolean;
};

const collectFromDirectory = (
  directory: string,
  excludedDirectories: ReadonlySet<string>,
  options: RepositoryFileCollectionOptions,
): string[] => {
  if (!fs.existsSync(directory)) return [];

  const files: string[] = [];
  for (const entry of fs.readdirSync(directory, { withFileTypes: true })) {
    if (excludedDirectories.has(entry.name)) continue;
    const filePath = path.join(directory, entry.name);
    if (entry.isDirectory()) {
      files.push(...collectFromDirectory(filePath, excludedDirectories, options));
      continue;
    }
    if (!entry.isFile()) continue;
    if (options.extensions && !options.extensions.some((extension) => entry.name.endsWith(extension))) continue;
    if (options.includeFile && !options.includeFile(filePath)) continue;
    files.push(filePath);
  }
  return files;
};

export const collectRepositoryFiles = (
  roots: readonly string[],
  options: RepositoryFileCollectionOptions = {},
): string[] => {
  const excludedDirectories = new Set([
    ...STANDARD_EXCLUDED_DIRECTORIES,
    ...(options.additionalExcludedDirectories ?? []),
  ]);
  return roots.flatMap((root) => collectFromDirectory(root, excludedDirectories, options));
};
