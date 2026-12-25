import type { z } from "zod";
import type { SystemSettingsResponse } from "@/types/api/types.gen";
import { zMaintenanceExecutionSettings } from "@/types/api/zod.gen";

export const maintenanceSettingsFormSchema = zMaintenanceExecutionSettings;

export type MaintenanceExecutionFormData = z.input<typeof maintenanceSettingsFormSchema>;
export type MaintenanceExecutionSubmitData = z.output<typeof maintenanceSettingsFormSchema>;

export const formValuesFromMaintenanceSettings = (settings: SystemSettingsResponse): MaintenanceExecutionFormData => {
  const maintenance = settings.maintenance;
  return {
    cleanup_old_sessions: {
      batch_limit: maintenance.cleanup_old_sessions.batch_limit,
      retention_days: maintenance.cleanup_old_sessions.retention_days,
    },
    cleanup_expired_pending_media: {
      pending_retention_seconds: maintenance.cleanup_expired_pending_media.pending_retention_seconds,
      page_limit: maintenance.cleanup_expired_pending_media.page_limit,
      expired_pending_warning_threshold: maintenance.cleanup_expired_pending_media.expired_pending_warning_threshold,
    },
    scan_media_integrity: {
      scan_max_pages: maintenance.scan_media_integrity.scan_max_pages,
      page_limit: maintenance.scan_media_integrity.page_limit,
    },
    cleanup_orphaned_media: {
      candidate_page_limit: maintenance.cleanup_orphaned_media.candidate_page_limit,
      claim_batch_limit: maintenance.cleanup_orphaned_media.claim_batch_limit,
      claim_retry_seconds: maintenance.cleanup_orphaned_media.claim_retry_seconds,
      orphaned_warning_threshold: maintenance.cleanup_orphaned_media.orphaned_warning_threshold,
    },
    cleanup_expired_temporary_assets: { batch_size: maintenance.cleanup_expired_temporary_assets.batch_size },
    cleanup_expired_browser_check_users: {
      batch_size: maintenance.cleanup_expired_browser_check_users.batch_size,
    },
    cleanup_expired_runtime_records: {
      batch_limit: maintenance.cleanup_expired_runtime_records.batch_limit,
      device_info_retention_days: maintenance.cleanup_expired_runtime_records.device_info_retention_days,
      model_lease_retention_days: maintenance.cleanup_expired_runtime_records.model_lease_retention_days,
      auth_session_retention_days: maintenance.cleanup_expired_runtime_records.auth_session_retention_days,
    },
  };
};

/** Shipped defaults of the database-owned execution limits, taken from the generated schema. */
export const maintenanceSettingsDefaults: MaintenanceExecutionFormData = zMaintenanceExecutionSettings.parse({
  cleanup_old_sessions: {},
  cleanup_expired_pending_media: {},
  scan_media_integrity: {},
  cleanup_orphaned_media: {},
  cleanup_expired_temporary_assets: {},
  cleanup_expired_browser_check_users: {},
  cleanup_expired_runtime_records: {},
});
