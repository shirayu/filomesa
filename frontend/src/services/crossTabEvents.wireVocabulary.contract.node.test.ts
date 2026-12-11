import { createHash } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { parseJsonObject } from "@/test/utils/typed-test-fixtures";
import {
  CHAT_SESSION_CHANGED_MUTATION,
  CHAT_SESSION_GENERATION_PHASE,
  CROSS_TAB_EVENT_TYPE,
} from "@/types/api/contracts.gen";

interface WireVocabularyFixture {
  cross_tab_event_type: Record<string, string>;
  chat_session_changed_mutation: Record<string, string>;
}

interface GenerationStateLifecycleRow {
  slug: string;
  kind: string;
  description: string;
}

interface GenerationStateContractFixture {
  pre_migration_fixture_path: string;
  pre_migration_fixture_sha256: string;
  cross_tab_event_type_additions: Record<string, string>;
  chat_session_generation_phase: Record<string, string>;
  generation_state_payload_fields: string[];
  producers: string[];
  subscribers: string[];
  lifecycle_paths: GenerationStateLifecycleRow[];
}

const GENERATION_STATE_LIFECYCLE_KINDS = new Set(["phase", "clear", "non-effect"]);

const parseStringRecord = (value: unknown): Record<string, string> => {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new Error("Expected a string record");
  }
  const entries = Object.entries(value);
  if (entries.some(([, entry]) => typeof entry !== "string")) {
    throw new Error("Expected a string record");
  }
  return Object.fromEntries(entries.map(([key, entry]) => [key, String(entry)]));
};

const parseStringArray = (value: unknown): string[] => {
  if (!Array.isArray(value) || value.some((entry) => typeof entry !== "string")) {
    throw new Error("Expected a string array");
  }
  return value.map((entry) => String(entry));
};

const parseLifecycleRows = (value: unknown): GenerationStateLifecycleRow[] => {
  if (!Array.isArray(value) || value.length === 0) {
    throw new Error("Expected a non-empty lifecycle path array");
  }
  return value.map((entry) => {
    const row = parseJsonObject(JSON.stringify(entry));
    if (typeof row.slug !== "string" || typeof row.kind !== "string" || typeof row.description !== "string") {
      throw new Error("Expected lifecycle rows with slug, kind, and description strings");
    }
    return { slug: row.slug, kind: row.kind, description: row.description };
  });
};

const fixtureRoot = path.resolve(process.cwd(), "tests/fixtures/cross_tab_event");
const wireVocabularyRaw = fs.readFileSync(path.join(fixtureRoot, "wire-vocabulary.json"), "utf8");
const parsedWireVocabulary = parseJsonObject(wireVocabularyRaw);
const wireVocabularyFixture: WireVocabularyFixture = {
  cross_tab_event_type: parseStringRecord(parsedWireVocabulary.cross_tab_event_type),
  chat_session_changed_mutation: parseStringRecord(parsedWireVocabulary.chat_session_changed_mutation),
};

const parsedGenerationStateContract = parseJsonObject(
  fs.readFileSync(path.join(fixtureRoot, "generation-state-contract.json"), "utf8"),
);
const generationStateContractFixture: GenerationStateContractFixture = {
  pre_migration_fixture_path: String(parsedGenerationStateContract.pre_migration_fixture_path),
  pre_migration_fixture_sha256: String(parsedGenerationStateContract.pre_migration_fixture_sha256),
  cross_tab_event_type_additions: parseStringRecord(parsedGenerationStateContract.cross_tab_event_type_additions),
  chat_session_generation_phase: parseStringRecord(parsedGenerationStateContract.chat_session_generation_phase),
  generation_state_payload_fields: parseStringArray(parsedGenerationStateContract.generation_state_payload_fields),
  producers: parseStringArray(parsedGenerationStateContract.producers),
  subscribers: parseStringArray(parsedGenerationStateContract.subscribers),
  lifecycle_paths: parseLifecycleRows(parsedGenerationStateContract.lifecycle_paths),
};

describe("cross-tab event generated contract values", () => {
  it("keeps every frozen pre-migration wire vocabulary entry for CROSS_TAB_EVENT_TYPE", () => {
    const generatedEventTypes: Record<string, string> = CROSS_TAB_EVENT_TYPE;
    for (const [name, value] of Object.entries(wireVocabularyFixture.cross_tab_event_type)) {
      expect(generatedEventTypes[name]).toBe(value);
    }
  });

  it("matches the frozen pre-migration wire vocabulary fixture for CHAT_SESSION_CHANGED_MUTATION", () => {
    expect(CHAT_SESSION_CHANGED_MUTATION).toEqual(wireVocabularyFixture.chat_session_changed_mutation);
  });
});

describe("generation-state additive contract rows", () => {
  it("pins the pre-migration fixture identity through its digest", () => {
    expect(generationStateContractFixture.pre_migration_fixture_path).toBe(
      "tests/fixtures/cross_tab_event/wire-vocabulary.json",
    );
    expect(createHash("sha256").update(wireVocabularyRaw).digest("hex")).toBe(
      generationStateContractFixture.pre_migration_fixture_sha256,
    );
  });

  it("stays additive instead of rewriting the frozen pre-migration rows", () => {
    const frozenEventValues = new Set(Object.values(wireVocabularyFixture.cross_tab_event_type));
    const frozenMutationValues = new Set(Object.values(wireVocabularyFixture.chat_session_changed_mutation));
    const additions = Object.values(generationStateContractFixture.cross_tab_event_type_additions);
    const phases = Object.values(generationStateContractFixture.chat_session_generation_phase);
    expect(additions.length).toBeGreaterThan(0);
    expect(phases.length).toBeGreaterThan(0);
    expect(additions.some((value) => frozenEventValues.has(value))).toBe(false);
    expect(phases.some((value) => frozenMutationValues.has(value))).toBe(false);
  });

  it("keeps the payload schema closed to sessionId, episodeId, and phase", () => {
    expect([...generationStateContractFixture.generation_state_payload_fields].sort()).toEqual([
      "episodeId",
      "phase",
      "sessionId",
    ]);
  });

  it("keeps lifecycle inventory slugs unique and kinds closed", () => {
    const rows = generationStateContractFixture.lifecycle_paths;
    const slugs = rows.map((row) => row.slug);
    expect(new Set(slugs).size).toBe(slugs.length);
    for (const row of rows) {
      expect(GENERATION_STATE_LIFECYCLE_KINDS.has(row.kind)).toBe(true);
      expect(row.description.trim().length).toBeGreaterThan(0);
    }
  });

  it("assigns disjoint production producer and subscriber owners", () => {
    const { producers, subscribers } = generationStateContractFixture;
    expect(producers.length).toBeGreaterThan(0);
    expect(subscribers.length).toBeGreaterThan(0);
    expect(producers.some((producer) => subscribers.includes(producer))).toBe(false);
  });
});

describe("cross-tab event generated contract values with generation-state additions", () => {
  it("matches the union of frozen and additive rows for CROSS_TAB_EVENT_TYPE in both directions", () => {
    const union = {
      ...wireVocabularyFixture.cross_tab_event_type,
      ...generationStateContractFixture.cross_tab_event_type_additions,
    };
    expect(CROSS_TAB_EVENT_TYPE).toEqual(union);
    expect(union).toEqual(CROSS_TAB_EVENT_TYPE);
  });

  it("matches the additive rows for CHAT_SESSION_GENERATION_PHASE in both directions", () => {
    expect(CHAT_SESSION_GENERATION_PHASE).toEqual(generationStateContractFixture.chat_session_generation_phase);
    expect(generationStateContractFixture.chat_session_generation_phase).toEqual(CHAT_SESSION_GENERATION_PHASE);
  });
});
