import * as z from "zod";
import type { UserSettingExportResponse } from "@/types/api/types.gen";
import { zUserSettingExportResponse } from "@/types/api/zod.gen";

export const SETTING_IMPORT_ERROR_CODE = {
  INVALID_JSON: "settingImport.error.invalidJson",
  SCHEMA_VERSION_MISMATCH: "settingImport.error.schemaVersionMismatch",
  INVALID_SHAPE: "settingImport.error.invalidShape",
} as const;

export type SettingImportErrorCode = (typeof SETTING_IMPORT_ERROR_CODE)[keyof typeof SETTING_IMPORT_ERROR_CODE];

export class SettingImportError extends Error {
  readonly code: SettingImportErrorCode;

  constructor(code: SettingImportErrorCode, message: string) {
    super(message);
    this.code = code;
    this.name = "SettingImportError";
  }
}

const strictEnvelopeSchema = zUserSettingExportResponse.strict();

const schemaVersionEnvelopeSchema = z.object({ schema_version: zUserSettingExportResponse.shape.schema_version });

export const parseSettingExportEnvelope = (json: string): UserSettingExportResponse => {
  let parsed: unknown;
  try {
    parsed = JSON.parse(json);
  } catch {
    throw new SettingImportError(SETTING_IMPORT_ERROR_CODE.INVALID_JSON, "Setting import file must be valid JSON");
  }

  if (typeof parsed === "object" && parsed !== null && !Array.isArray(parsed)) {
    const schemaVersionResult = schemaVersionEnvelopeSchema.safeParse(parsed);
    if (!schemaVersionResult.success) {
      throw new SettingImportError(
        SETTING_IMPORT_ERROR_CODE.SCHEMA_VERSION_MISMATCH,
        "Setting import schema_version is missing or unsupported",
      );
    }
  }

  const result = strictEnvelopeSchema.safeParse(parsed);
  if (!result.success) {
    throw new SettingImportError(
      SETTING_IMPORT_ERROR_CODE.INVALID_SHAPE,
      result.error.issues.map((issue) => `${issue.path.join(".")}: ${issue.message}`).join("; "),
    );
  }

  return result.data;
};
