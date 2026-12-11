import type { z } from "zod";
import type { ExportLimitSettingsResponse, UpdateExportLimitSettingsRequest } from "@/types/api/types.gen";
import { zExportLimitSettingsResponse, zUpdateExportLimitSettingsRequest } from "@/types/api/zod.gen";
import { parseByteSize } from "@/types/semantic-types.gen";

export const exportLimitSettingsSchema = zUpdateExportLimitSettingsRequest;
export const exportLimitDefaults = zExportLimitSettingsResponse.parse({});

export type ExportLimitSettingsFormData = z.input<typeof exportLimitSettingsSchema>;
export type ExportLimitSettingsSubmitData = z.output<typeof exportLimitSettingsSchema>;

export const formValuesFromExportLimits = (settings: ExportLimitSettingsResponse): ExportLimitSettingsFormData => ({
  zip_max_sessions: settings.zip_max_sessions,
  zip_max_media_total_bytes: settings.zip_max_media_total_bytes,
  zip_import_max_archive_bytes: settings.zip_import_max_archive_bytes,
  zip_import_max_uncompressed_bytes: settings.zip_import_max_uncompressed_bytes,
  zip_import_max_members: settings.zip_import_max_members,
  export_job_retention_seconds: settings.export_job_retention_seconds,
  export_job_max_archive_bytes: settings.export_job_max_archive_bytes,
});

export const buildExportLimitSettingsRequest = (
  values: ExportLimitSettingsSubmitData,
): UpdateExportLimitSettingsRequest => ({
  zip_max_sessions: values.zip_max_sessions,
  zip_max_media_total_bytes: parseByteSize(values.zip_max_media_total_bytes),
  zip_import_max_archive_bytes: parseByteSize(values.zip_import_max_archive_bytes),
  zip_import_max_uncompressed_bytes: parseByteSize(values.zip_import_max_uncompressed_bytes),
  zip_import_max_members: values.zip_import_max_members,
  export_job_retention_seconds: values.export_job_retention_seconds,
  export_job_max_archive_bytes: parseByteSize(values.export_job_max_archive_bytes),
});
