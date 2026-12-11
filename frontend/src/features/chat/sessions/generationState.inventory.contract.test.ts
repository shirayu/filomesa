import fs from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { parseJsonObject } from "@/test/utils/typed-test-fixtures";

interface InventoryFixture {
  pre_migration_fixture_path: string;
  producers: string[];
  subscribers: string[];
  lifecycle_paths: { slug: string }[];
}

const repoRoot = process.cwd();

const parseStringArray = (value: unknown): string[] => {
  if (!Array.isArray(value) || value.some((entry) => typeof entry !== "string")) {
    throw new Error("Expected a string array");
  }
  return value.map((entry) => String(entry));
};

const parsedAdditiveContract = parseJsonObject(
  fs.readFileSync(path.resolve(repoRoot, "tests/fixtures/cross_tab_event/generation-state-contract.json"), "utf8"),
);
const additiveContractFixture: InventoryFixture = {
  pre_migration_fixture_path: String(parsedAdditiveContract.pre_migration_fixture_path),
  producers: parseStringArray(parsedAdditiveContract.producers),
  subscribers: parseStringArray(parsedAdditiveContract.subscribers),
  lifecycle_paths: (() => {
    const rows = parsedAdditiveContract.lifecycle_paths;
    if (!Array.isArray(rows) || rows.length === 0) {
      throw new Error("Expected lifecycle_paths rows");
    }
    return rows.map((row) => ({ slug: String(parseJsonObject(JSON.stringify(row)).slug) }));
  })(),
};

const parsedPreMigrationContract = parseJsonObject(
  fs.readFileSync(path.resolve(repoRoot, additiveContractFixture.pre_migration_fixture_path), "utf8"),
);
const preMigrationProducers = parseStringArray(parsedPreMigrationContract.producers);
const preMigrationSubscribers = parseStringArray(parsedPreMigrationContract.subscribers);

const isScannedSourceFile = (filePath: string): boolean => {
  const normalized = filePath.replaceAll(path.sep, "/");
  return (
    (normalized.endsWith(".ts") || normalized.endsWith(".tsx")) &&
    !normalized.endsWith(".gen.ts") &&
    !normalized.endsWith(".test.ts") &&
    !normalized.endsWith(".test.tsx") &&
    !normalized.includes("__tests__")
  );
};

const collectSourceFiles = (directory: string): string[] => {
  const collected: string[] = [];
  for (const entry of fs.readdirSync(directory, { withFileTypes: true })) {
    const entryPath = path.join(directory, entry.name);
    if (entry.isDirectory()) {
      collected.push(...collectSourceFiles(entryPath));
      continue;
    }
    if (isScannedSourceFile(entryPath)) {
      collected.push(entryPath);
    }
  }
  return collected;
};

const frontendSources = collectSourceFiles(path.resolve(repoRoot, "frontend", "src")).map((filePath) => ({
  relativePath: path.relative(repoRoot, filePath).replaceAll(path.sep, "/"),
  source: fs.readFileSync(filePath, "utf8"),
}));

const GENERATION_STATE_PRODUCER_PATTERN = /crossTabEventService\.publish\(/;
const GENERATION_STATE_SUBSCRIBER_PATTERN =
  /crossTabEventService\.subscribe\(\s*CROSS_TAB_EVENT_TYPE\.CHAT_SESSION_GENERATION_STATE/;
const GENERATION_STATE_REFERENCE_PATTERN = /CHAT_SESSION_GENERATION_STATE/;
const CURRENT_OWNER_BY_PRE_MIGRATION_PATH = new Map([
  ["frontend/src/features/settings/user/hooks/useSettingMutations.ts", "frontend/src/hooks/useSettingMutations.ts"],
]);

const toRepoRelative = (candidate: string): string => candidate.replaceAll(path.sep, "/");

describe("generation-state producer/subscriber inventory", () => {
  it("keeps additive producer assignment exact in both directions", () => {
    const assignedProducers = additiveContractFixture.producers;
    for (const producer of assignedProducers) {
      const entry = frontendSources.find((candidate) => candidate.relativePath === toRepoRelative(producer));
      expect(entry, `assigned producer ${producer} must exist in frontend/src`).toBeDefined();
      expect(entry?.source).toMatch(GENERATION_STATE_PRODUCER_PATTERN);
      expect(entry?.source).toMatch(GENERATION_STATE_REFERENCE_PATTERN);
    }
    const unassignedProducers = frontendSources.filter(
      (entry) =>
        GENERATION_STATE_PRODUCER_PATTERN.test(entry.source) &&
        GENERATION_STATE_REFERENCE_PATTERN.test(entry.source) &&
        !assignedProducers.includes(entry.relativePath),
    );
    expect(unassignedProducers.map((entry) => entry.relativePath)).toEqual([]);
  });

  it("keeps additive subscriber assignment exact in both directions", () => {
    const assignedSubscribers = additiveContractFixture.subscribers;
    for (const subscriber of assignedSubscribers) {
      const entry = frontendSources.find((candidate) => candidate.relativePath === toRepoRelative(subscriber));
      expect(entry, `assigned subscriber ${subscriber} must exist in frontend/src`).toBeDefined();
      expect(entry?.source).toMatch(GENERATION_STATE_SUBSCRIBER_PATTERN);
    }
    const unassignedSubscribers = frontendSources.filter(
      (entry) =>
        GENERATION_STATE_SUBSCRIBER_PATTERN.test(entry.source) && !assignedSubscribers.includes(entry.relativePath),
    );
    expect(unassignedSubscribers.map((entry) => entry.relativePath)).toEqual([]);
  });

  it("keeps pre-migration producer and subscriber rows wired to live transport call sites", () => {
    for (const producer of preMigrationProducers) {
      const currentOwner = CURRENT_OWNER_BY_PRE_MIGRATION_PATH.get(producer) ?? producer;
      const entry = frontendSources.find((candidate) => candidate.relativePath === toRepoRelative(currentOwner));
      expect(entry, `pre-migration producer ${producer} must exist in frontend/src`).toBeDefined();
      expect(entry?.source).toMatch(/crossTabEventService\.publish\(/);
    }
    for (const subscriber of preMigrationSubscribers) {
      const entry = frontendSources.find((candidate) => candidate.relativePath === toRepoRelative(subscriber));
      expect(entry, `pre-migration subscriber ${subscriber} must exist in frontend/src`).toBeDefined();
      expect(entry?.source).toMatch(/crossTabEventService\.subscribe\(/);
    }
  });
});

describe("generation-state lifecycle inventory", () => {
  it("proves every lifecycle inventory row by an executed marker in the lifecycle suite source", () => {
    const lifecycleTestSource = fs.readFileSync(
      path.resolve(repoRoot, "frontend/src/features/chat/sessions/useChatCrossTabGenerationHint.lifecycle.test.tsx"),
      "utf8",
    );
    const provenSlugs = [...lifecycleTestSource.matchAll(/markLifecyclePathProven\("([^"]+)"\)/g)].map(
      (match) => match[1] ?? "",
    );
    const inventorySlugs = additiveContractFixture.lifecycle_paths.map((row) => row.slug);
    expect([...new Set(provenSlugs)].sort()).toEqual([...inventorySlugs].sort());
  });
});
