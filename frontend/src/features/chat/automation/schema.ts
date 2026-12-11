import { WORKFLOW_DEFAULTS } from "@/types/workflow/contracts.gen";

const SUPPORTED_SCHEMA_VERSION = WORKFLOW_DEFAULTS.SCHEMA_VERSION;

const isRecord = (value: unknown): value is Record<string, unknown> => {
  return value !== null && typeof value === "object" && !Array.isArray(value);
};

export const parseSupportedSchemaVersion = (value: unknown): number | null => {
  if (typeof value !== "number" || !Number.isInteger(value) || value !== SUPPORTED_SCHEMA_VERSION) {
    return null;
  }
  return value;
};

export const readStoredSchemaVersion = (value: unknown): number | null => {
  if (!isRecord(value)) {
    return null;
  }
  const schemaVersion = value.schema_version;
  if (typeof schemaVersion !== "number" || !Number.isInteger(schemaVersion) || schemaVersion < 1) {
    return null;
  }
  return schemaVersion;
};

// Keep a migration hook for future schema versions.
export const migrateWorkflowDefinition = (
  definition: Record<string, unknown>,
  fromVersion: number,
): Record<string, unknown> | null => {
  if (fromVersion === SUPPORTED_SCHEMA_VERSION) {
    return definition;
  }
  return null;
};

export const getSupportedSchemaVersion = (): number => {
  return SUPPORTED_SCHEMA_VERSION;
};
