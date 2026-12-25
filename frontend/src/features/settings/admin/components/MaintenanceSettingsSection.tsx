import { SettingsReadOnlyGroup, SettingsReadOnlyRow } from "@/components/layout/body";
import type { VisualCategory } from "@/constants/visual-categories";
import type { SystemSettingsResponse } from "@/types/api/types.gen";

interface MaintenanceSettingsSectionProps {
  settings: SystemSettingsResponse;
  category: VisualCategory;
  t: (key: string) => string;
}

/**
 * Read-only maintenance scheduler/job settings groups for Admin Info.
 *
 * Split out of info.tsx to keep that page under the frontend-main line-count
 * budget; every field here maps 1:1 to MaintenanceSettingsResponse (see the
 * backend reviewed field inventory), and none of these rows carry an input
 * or save action.
 */
export function MaintenanceSettingsSection({ settings, category, t }: MaintenanceSettingsSectionProps) {
  const maintenance = settings.maintenance;

  return (
    <>
      <SettingsReadOnlyGroup title={t("settings.sections.maintenanceScheduler")} category={category}>
        <SettingsReadOnlyRow label={t("settings.fields.maintenanceEnabled")} value={maintenance.enabled} />
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceShutdownGraceSeconds")}
          value={maintenance.shutdown_grace_seconds}
        />
      </SettingsReadOnlyGroup>

      <SettingsReadOnlyGroup title={t("settings.sections.maintenanceImageTransformer")} category={category}>
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceMaxWorkers")}
          value={maintenance.image_transformer.max_workers}
        />
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceQueueLimit")}
          value={maintenance.image_transformer.queue_limit}
        />
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceAcquireTimeout")}
          value={maintenance.image_transformer.acquire_timeout}
        />
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceTransformTimeout")}
          value={maintenance.image_transformer.transform_timeout}
        />
      </SettingsReadOnlyGroup>

      <SettingsReadOnlyGroup title={t("settings.sections.maintenancePasswordHasher")} category={category}>
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceMaxWorkers")}
          value={maintenance.password_hasher.max_workers}
        />
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceQueueLimit")}
          value={maintenance.password_hasher.queue_limit}
        />
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceAcquireTimeout")}
          value={maintenance.password_hasher.acquire_timeout}
        />
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceCallTimeout")}
          value={maintenance.password_hasher.call_timeout}
        />
      </SettingsReadOnlyGroup>

      <SettingsReadOnlyGroup title={t("settings.sections.maintenanceCleanupOldSessions")} category={category}>
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceEnabled")}
          value={maintenance.cleanup_old_sessions.enabled}
        />
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceIntervalSeconds")}
          value={maintenance.cleanup_old_sessions.interval_seconds}
        />
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceStartupDelaySeconds")}
          value={maintenance.cleanup_old_sessions.startup_delay_seconds}
        />
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceTimeoutSeconds")}
          value={maintenance.cleanup_old_sessions.timeout_seconds}
        />
      </SettingsReadOnlyGroup>

      <SettingsReadOnlyGroup title={t("settings.sections.maintenanceCleanupExpiredPendingMedia")} category={category}>
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceEnabled")}
          value={maintenance.cleanup_expired_pending_media.enabled}
        />
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceIntervalSeconds")}
          value={maintenance.cleanup_expired_pending_media.interval_seconds}
        />
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceStartupDelaySeconds")}
          value={maintenance.cleanup_expired_pending_media.startup_delay_seconds}
        />
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceTimeoutSeconds")}
          value={maintenance.cleanup_expired_pending_media.timeout_seconds}
        />
      </SettingsReadOnlyGroup>

      <SettingsReadOnlyGroup title={t("settings.sections.maintenanceScanMediaIntegrity")} category={category}>
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceEnabled")}
          value={maintenance.scan_media_integrity.enabled}
        />
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceIntervalSeconds")}
          value={maintenance.scan_media_integrity.interval_seconds}
        />
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceStartupDelaySeconds")}
          value={maintenance.scan_media_integrity.startup_delay_seconds}
        />
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceTimeoutSeconds")}
          value={maintenance.scan_media_integrity.timeout_seconds}
        />
      </SettingsReadOnlyGroup>

      <SettingsReadOnlyGroup title={t("settings.sections.maintenanceCleanupOrphanedMedia")} category={category}>
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceEnabled")}
          value={maintenance.cleanup_orphaned_media.enabled}
        />
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceIntervalSeconds")}
          value={maintenance.cleanup_orphaned_media.interval_seconds}
        />
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceStartupDelaySeconds")}
          value={maintenance.cleanup_orphaned_media.startup_delay_seconds}
        />
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceTimeoutSeconds")}
          value={maintenance.cleanup_orphaned_media.timeout_seconds}
        />
      </SettingsReadOnlyGroup>

      <SettingsReadOnlyGroup
        title={t("settings.sections.maintenanceCleanupExpiredTemporaryAssets")}
        category={category}
      >
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceEnabled")}
          value={maintenance.cleanup_expired_temporary_assets.enabled}
        />
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceIntervalSeconds")}
          value={maintenance.cleanup_expired_temporary_assets.interval_seconds}
        />
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceStartupDelaySeconds")}
          value={maintenance.cleanup_expired_temporary_assets.startup_delay_seconds}
        />
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceTimeoutSeconds")}
          value={maintenance.cleanup_expired_temporary_assets.timeout_seconds}
        />
      </SettingsReadOnlyGroup>

      <SettingsReadOnlyGroup
        title={t("settings.sections.maintenanceCleanupExpiredBrowserCheckUsers")}
        category={category}
      >
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceEnabled")}
          value={maintenance.cleanup_expired_browser_check_users.enabled}
        />
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceIntervalSeconds")}
          value={maintenance.cleanup_expired_browser_check_users.interval_seconds}
        />
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceStartupDelaySeconds")}
          value={maintenance.cleanup_expired_browser_check_users.startup_delay_seconds}
        />
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceTimeoutSeconds")}
          value={maintenance.cleanup_expired_browser_check_users.timeout_seconds}
        />
      </SettingsReadOnlyGroup>

      <SettingsReadOnlyGroup title={t("settings.sections.maintenanceCleanupExpiredRuntimeRecords")} category={category}>
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceEnabled")}
          value={maintenance.cleanup_expired_runtime_records.enabled}
        />
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceIntervalSeconds")}
          value={maintenance.cleanup_expired_runtime_records.interval_seconds}
        />
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceStartupDelaySeconds")}
          value={maintenance.cleanup_expired_runtime_records.startup_delay_seconds}
        />
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceTimeoutSeconds")}
          value={maintenance.cleanup_expired_runtime_records.timeout_seconds}
        />
      </SettingsReadOnlyGroup>

      <SettingsReadOnlyGroup title={t("settings.sections.maintenanceModelLeaseScheduler")} category={category}>
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceEnabled")}
          value={maintenance.model_lease_scheduler.enabled}
        />
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceIntervalSeconds")}
          value={maintenance.model_lease_scheduler.interval_seconds}
        />
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceStartupDelaySeconds")}
          value={maintenance.model_lease_scheduler.startup_delay_seconds}
        />
        <SettingsReadOnlyRow
          label={t("settings.fields.maintenanceTimeoutSeconds")}
          value={maintenance.model_lease_scheduler.timeout_seconds}
        />
      </SettingsReadOnlyGroup>
    </>
  );
}
