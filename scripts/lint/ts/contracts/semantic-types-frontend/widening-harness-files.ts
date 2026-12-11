import path from "node:path";

export interface WideningFixtureFile {
  readonly path: string;
  readonly source: string;
}

export interface WideningFixtureGroup {
  readonly groupId: string;
  readonly files: readonly WideningFixtureFile[];
  readonly entryFilePath: string;
}

export interface NormalizedWideningFixtureGroup {
  readonly groupId: string;
  readonly files: readonly WideningFixtureFile[];
  readonly entryFilePath: string;
}

export const normalizeFixtureGroup = (group: WideningFixtureGroup): NormalizedWideningFixtureGroup => {
  const groupId = normalizeGroupId(group.groupId);
  const files = normalizeFixtureFiles(group.files);
  const entryFilePath = normalizeFixtureRelativePath(group.entryFilePath, "entry file path");
  if (!files.some((file) => file.path === entryFilePath)) {
    throw new Error(`entry fixture file is missing for group ${groupId}: ${entryFilePath}`);
  }
  return { groupId, files, entryFilePath };
};

export const normalizeFixtureRelativePath = (value: string, label: string): string => {
  const slashNormalized = value.replaceAll("\\", "/");
  const normalized = path.posix.normalize(slashNormalized);
  if (
    !slashNormalized ||
    normalized === "." ||
    path.posix.isAbsolute(slashNormalized) ||
    // regex: justified - parses repository source for repository analysis or contract tooling
    /^[A-Za-z]:\//.test(slashNormalized) ||
    normalized === ".." ||
    normalized.startsWith("../") ||
    normalized.includes("\u0000")
  ) {
    throw new Error(`${label} must be a non-empty path below the fixture root: ${value}`);
  }
  return normalized;
};

const normalizeGroupId = (groupId: string): string => {
  const slashNormalized = groupId.replaceAll("\\", "/");
  const normalized = path.posix.normalize(slashNormalized);
  if (
    !groupId ||
    normalized !== slashNormalized ||
    normalized === "." ||
    path.posix.isAbsolute(slashNormalized) ||
    normalized.includes("/") ||
    normalized === ".." ||
    normalized.startsWith("../") ||
    normalized.includes("\u0000")
  ) {
    throw new Error(`fixture group ID must be a single safe path segment: ${groupId}`);
  }
  return normalized;
};

export const normalizeFixtureFiles = (files: readonly WideningFixtureFile[]): readonly WideningFixtureFile[] => {
  const paths = new Set<string>();
  return files.map((file) => {
    const normalizedPath = normalizeFixtureRelativePath(file.path, "fixture file path");
    if (paths.has(normalizedPath)) throw new Error(`duplicate normalized fixture path: ${normalizedPath}`);
    paths.add(normalizedPath);
    return { ...file, path: normalizedPath };
  });
};
