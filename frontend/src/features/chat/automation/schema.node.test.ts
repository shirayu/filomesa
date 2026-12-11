import { describe, expect, it } from "vitest";
import { WORKFLOW_DEFAULTS } from "@/types/workflow/contracts.gen";
import {
  getSupportedSchemaVersion,
  migrateWorkflowDefinition,
  parseSupportedSchemaVersion,
  readStoredSchemaVersion,
} from "./schema";

const SUPPORTED = WORKFLOW_DEFAULTS.SCHEMA_VERSION;

describe("parseSupportedSchemaVersion", () => {
  it("returns the version when it equals the supported schema version", () => {
    expect(parseSupportedSchemaVersion(SUPPORTED)).toBe(SUPPORTED);
  });

  it("returns null for a different integer version", () => {
    expect(parseSupportedSchemaVersion(SUPPORTED + 1)).toBeNull();
    expect(parseSupportedSchemaVersion(SUPPORTED - 1)).toBeNull();
  });

  it("returns null for non-integer values", () => {
    expect(parseSupportedSchemaVersion(2.5)).toBeNull();
    expect(parseSupportedSchemaVersion("2")).toBeNull();
    expect(parseSupportedSchemaVersion(null)).toBeNull();
    expect(parseSupportedSchemaVersion(undefined)).toBeNull();
  });
});

describe("readStoredSchemaVersion", () => {
  it("returns the schema_version when it is a valid positive integer", () => {
    expect(readStoredSchemaVersion({ schema_version: 1 })).toBe(1);
    expect(readStoredSchemaVersion({ schema_version: 2 })).toBe(2);
    expect(readStoredSchemaVersion({ schema_version: 99 })).toBe(99);
  });

  it("returns null for zero or negative schema_version", () => {
    expect(readStoredSchemaVersion({ schema_version: 0 })).toBeNull();
    expect(readStoredSchemaVersion({ schema_version: -1 })).toBeNull();
  });

  it("returns null for non-integer schema_version", () => {
    expect(readStoredSchemaVersion({ schema_version: 1.5 })).toBeNull();
    expect(readStoredSchemaVersion({ schema_version: "2" })).toBeNull();
  });

  it("returns null for non-object inputs", () => {
    expect(readStoredSchemaVersion(null)).toBeNull();
    expect(readStoredSchemaVersion(undefined)).toBeNull();
    expect(readStoredSchemaVersion("string")).toBeNull();
    expect(readStoredSchemaVersion(42)).toBeNull();
    expect(readStoredSchemaVersion([])).toBeNull();
  });

  it("returns null when schema_version is missing", () => {
    expect(readStoredSchemaVersion({})).toBeNull();
    expect(readStoredSchemaVersion({ other: 2 })).toBeNull();
  });
});

describe("migrateWorkflowDefinition", () => {
  it("returns the definition unchanged when fromVersion matches supported version", () => {
    const definition = { id: "wf-1", schema_version: SUPPORTED, steps: [] };
    const result = migrateWorkflowDefinition(definition, SUPPORTED);
    expect(result).toBe(definition);
  });

  it("returns null for unsupported fromVersion (future migration hook)", () => {
    const definition = { id: "wf-1", schema_version: 1, steps: [] };
    expect(migrateWorkflowDefinition(definition, 1)).toBeNull();
  });

  it("returns null for a version different from supported", () => {
    const definition = { id: "wf-1", schema_version: 99, steps: [] };
    expect(migrateWorkflowDefinition(definition, 99)).toBeNull();
  });
});

describe("getSupportedSchemaVersion", () => {
  it("returns the current supported schema version constant", () => {
    expect(getSupportedSchemaVersion()).toBe(SUPPORTED);
  });
});
