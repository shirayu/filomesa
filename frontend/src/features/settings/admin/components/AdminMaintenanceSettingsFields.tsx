import type { ReactNode } from "react";
import { type FieldErrors, type FieldPathError, get, type RegisterOptions, type UseFormReturn } from "react-hook-form";
import { SettingsFormRow, SettingsGroup, SettingsSection, settingsDefaultShown } from "@/components/layout/body";
import { SURFACE_LAYOUT } from "@/components/layout/layout-tokens";
import { TypedFormControl } from "@/components/ui/form-field";
import { Label } from "@/components/ui/label";
import type { VisualCategory } from "@/constants/visual-categories";
import type {
  MaintenanceExecutionFormData,
  MaintenanceExecutionSubmitData,
} from "@/features/settings/admin/utils/maintenanceSettingsForm";

type FieldName =
  | "cleanup_old_sessions.batch_limit"
  | "cleanup_old_sessions.retention_days"
  | "cleanup_expired_pending_media.pending_retention_seconds"
  | "cleanup_expired_pending_media.page_limit"
  | "cleanup_expired_pending_media.expired_pending_warning_threshold"
  | "scan_media_integrity.scan_max_pages"
  | "scan_media_integrity.page_limit"
  | "cleanup_orphaned_media.candidate_page_limit"
  | "cleanup_orphaned_media.claim_batch_limit"
  | "cleanup_orphaned_media.claim_retry_seconds"
  | "cleanup_orphaned_media.orphaned_warning_threshold"
  | "cleanup_expired_temporary_assets.batch_size"
  | "cleanup_expired_browser_check_users.batch_size"
  | "cleanup_expired_runtime_records.batch_limit"
  | "cleanup_expired_runtime_records.device_info_retention_days"
  | "cleanup_expired_runtime_records.model_lease_retention_days"
  | "cleanup_expired_runtime_records.auth_session_retention_days";

type FieldDefinition = {
  name: FieldName;
  label: string;
  rules?: RegisterOptions<MaintenanceExecutionFormData, FieldName>;
};
type FieldGroup = { title: string; fields: FieldDefinition[] };

function NumericField({
  control,
  dirtyFields,
  errors,
  field,
  hint,
}: {
  control: UseFormReturn<MaintenanceExecutionFormData, unknown, MaintenanceExecutionSubmitData>["control"];
  dirtyFields: UseFormReturn<
    MaintenanceExecutionFormData,
    unknown,
    MaintenanceExecutionSubmitData
  >["formState"]["dirtyFields"];
  errors: FieldErrors<MaintenanceExecutionFormData>;
  field: FieldDefinition;
  hint: ReactNode;
}) {
  const error = get<FieldErrors<MaintenanceExecutionFormData>, FieldPathError<MaintenanceExecutionFormData, FieldName>>(
    errors,
    field.name,
  )?.message;
  return (
    <SettingsFormRow
      dirty={Boolean(get(dirtyFields, field.name))}
      label={<Label htmlFor={field.name}>{field.label}</Label>}
      control={
        <TypedFormControl
          control={control}
          name={field.name}
          type="number"
          rules={field.rules}
          min={1}
          step={1}
          className={SURFACE_LAYOUT.settingsField.numericControl}
        />
      }
      defaultHint={settingsDefaultShown(hint)}
      feedback={{ error: typeof error === "string" ? error : undefined }}
    />
  );
}

export function AdminMaintenanceSettingsFields({
  control,
  dirtyFields,
  errors,
  category,
  defaultHint,
  t,
}: {
  control: UseFormReturn<MaintenanceExecutionFormData, unknown, MaintenanceExecutionSubmitData>["control"];
  dirtyFields: UseFormReturn<
    MaintenanceExecutionFormData,
    unknown,
    MaintenanceExecutionSubmitData
  >["formState"]["dirtyFields"];
  errors: FieldErrors<MaintenanceExecutionFormData>;
  category: VisualCategory;
  defaultHint: (name: FieldName) => ReactNode;
  t: (key: string) => string;
}) {
  const groups: FieldGroup[] = [
    {
      title: t("settings.sections.maintenanceCleanupOldSessions"),
      fields: [
        { name: "cleanup_old_sessions.batch_limit", label: t("settings.fields.maintenanceBatchLimit") },
        { name: "cleanup_old_sessions.retention_days", label: t("settings.fields.maintenanceRetentionDays") },
      ],
    },
    {
      title: t("settings.sections.maintenanceCleanupExpiredPendingMedia"),
      fields: [
        {
          name: "cleanup_expired_pending_media.pending_retention_seconds",
          label: t("settings.fields.maintenancePendingRetentionSeconds"),
        },
        { name: "cleanup_expired_pending_media.page_limit", label: t("settings.fields.maintenancePageLimit") },
        {
          name: "cleanup_expired_pending_media.expired_pending_warning_threshold",
          label: t("settings.fields.maintenanceExpiredPendingWarningThreshold"),
        },
      ],
    },
    {
      title: t("settings.sections.maintenanceScanMediaIntegrity"),
      fields: [
        { name: "scan_media_integrity.scan_max_pages", label: t("settings.fields.maintenanceScanMaxPages") },
        { name: "scan_media_integrity.page_limit", label: t("settings.fields.maintenancePageLimit") },
      ],
    },
    {
      title: t("settings.sections.maintenanceCleanupOrphanedMedia"),
      fields: [
        {
          name: "cleanup_orphaned_media.candidate_page_limit",
          label: t("settings.fields.maintenanceCandidatePageLimit"),
        },
        { name: "cleanup_orphaned_media.claim_batch_limit", label: t("settings.fields.maintenanceClaimBatchLimit") },
        {
          name: "cleanup_orphaned_media.claim_retry_seconds",
          label: t("settings.fields.maintenanceClaimRetrySeconds"),
        },
        {
          name: "cleanup_orphaned_media.orphaned_warning_threshold",
          label: t("settings.fields.maintenanceOrphanedWarningThreshold"),
        },
      ],
    },
    {
      title: t("settings.sections.maintenanceCleanupExpiredTemporaryAssets"),
      fields: [
        {
          name: "cleanup_expired_temporary_assets.batch_size",
          label: t("settings.fields.maintenanceBatchSize"),
        },
      ],
    },
    {
      title: t("settings.sections.maintenanceCleanupExpiredBrowserCheckUsers"),
      fields: [
        {
          name: "cleanup_expired_browser_check_users.batch_size",
          label: t("settings.fields.maintenanceBatchSize"),
        },
      ],
    },
    {
      title: t("settings.sections.maintenanceCleanupExpiredRuntimeRecords"),
      fields: [
        {
          name: "cleanup_expired_runtime_records.batch_limit",
          label: t("settings.fields.maintenanceTargetBatchLimit"),
        },
        {
          name: "cleanup_expired_runtime_records.device_info_retention_days",
          label: t("settings.fields.maintenanceDeviceInfoRetentionDays"),
        },
        {
          name: "cleanup_expired_runtime_records.model_lease_retention_days",
          label: t("settings.fields.maintenanceModelLeaseRetentionDays"),
        },
        {
          name: "cleanup_expired_runtime_records.auth_session_retention_days",
          label: t("settings.fields.maintenanceAuthSessionRetentionDays"),
        },
      ],
    },
  ];

  return (
    <SettingsSection title={t("settings.sections.maintenanceExecution")} category={category}>
      {groups.map((group) => (
        <SettingsGroup key={group.title} title={group.title} headingLevel="h3">
          {group.fields.map((field) => (
            <NumericField
              key={field.name}
              control={control}
              dirtyFields={dirtyFields}
              errors={errors}
              field={field}
              hint={defaultHint(field.name)}
            />
          ))}
        </SettingsGroup>
      ))}
    </SettingsSection>
  );
}
