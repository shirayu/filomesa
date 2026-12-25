import { describe, expect, it } from "vitest";
import type { ZodType } from "zod";
import { USER_SETTING_DEFAULTS, USER_SETTING_INPUT_CONSTRAINTS } from "@/types/api/contracts.gen";
import {
  zChatStreamingSettings,
  zChatTitleGenerationSettings,
  zCleanupExpiredBrowserCheckUsersExecutionSettings,
  zCleanupExpiredPendingMediaExecutionSettings,
  zCleanupExpiredRuntimeRecordsExecutionSettings,
  zCleanupExpiredTemporaryAssetsExecutionSettings,
  zCleanupOldSessionsExecutionSettings,
  zCleanupOrphanedMediaExecutionSettings,
  zMediaSettings,
  zNotificationSettingsUpdate,
  zScanMediaIntegrityExecutionSettings,
  zSystemMediaCleanupPolicy,
  zUpdateAttachmentsSettingRequest,
  zUpdateExportLimitSettingsRequest,
  zUserMediaCleanupPolicy,
} from "@/types/api/zod.gen";
import {
  settingsInputConstraintExcludedFields,
  settingsInputConstraintFixtures,
} from "./settings-input-constraints.fixture";

const maintenanceFieldSchemas: Record<string, ZodType> = {
  "cleanup_old_sessions.batch_limit": zCleanupOldSessionsExecutionSettings.shape.batch_limit,
  "cleanup_old_sessions.retention_days": zCleanupOldSessionsExecutionSettings.shape.retention_days,
  "cleanup_expired_pending_media.pending_retention_seconds":
    zCleanupExpiredPendingMediaExecutionSettings.shape.pending_retention_seconds,
  "cleanup_expired_pending_media.page_limit": zCleanupExpiredPendingMediaExecutionSettings.shape.page_limit,
  "cleanup_expired_pending_media.expired_pending_warning_threshold":
    zCleanupExpiredPendingMediaExecutionSettings.shape.expired_pending_warning_threshold,
  "scan_media_integrity.scan_max_pages": zScanMediaIntegrityExecutionSettings.shape.scan_max_pages,
  "scan_media_integrity.page_limit": zScanMediaIntegrityExecutionSettings.shape.page_limit,
  "cleanup_orphaned_media.candidate_page_limit": zCleanupOrphanedMediaExecutionSettings.shape.candidate_page_limit,
  "cleanup_orphaned_media.claim_batch_limit": zCleanupOrphanedMediaExecutionSettings.shape.claim_batch_limit,
  "cleanup_orphaned_media.claim_retry_seconds": zCleanupOrphanedMediaExecutionSettings.shape.claim_retry_seconds,
  "cleanup_orphaned_media.orphaned_warning_threshold":
    zCleanupOrphanedMediaExecutionSettings.shape.orphaned_warning_threshold,
  "cleanup_expired_temporary_assets.batch_size": zCleanupExpiredTemporaryAssetsExecutionSettings.shape.batch_size,
  "cleanup_expired_browser_check_users.batch_size": zCleanupExpiredBrowserCheckUsersExecutionSettings.shape.batch_size,
  "cleanup_expired_runtime_records.batch_limit": zCleanupExpiredRuntimeRecordsExecutionSettings.shape.batch_limit,
  "cleanup_expired_runtime_records.device_info_retention_days":
    zCleanupExpiredRuntimeRecordsExecutionSettings.shape.device_info_retention_days,
  "cleanup_expired_runtime_records.model_lease_retention_days":
    zCleanupExpiredRuntimeRecordsExecutionSettings.shape.model_lease_retention_days,
  "cleanup_expired_runtime_records.auth_session_retention_days":
    zCleanupExpiredRuntimeRecordsExecutionSettings.shape.auth_session_retention_days,
};

const fieldSchemasByContract: Record<string, Record<string, ZodType>> = {
  zUpdateExportLimitSettingsRequest: zUpdateExportLimitSettingsRequest.shape,
  zMediaSettings: zMediaSettings.shape,
  zSystemMediaCleanupPolicy: {
    "media_cleanup_policy.delayed_seconds": zSystemMediaCleanupPolicy.shape.delayed_seconds,
  },
  zMaintenanceExecutionSettings: maintenanceFieldSchemas,
  zChatStreamingSettings: {
    "chat_streaming.abort_persist_timeout_seconds": zChatStreamingSettings.shape.abort_persist_timeout_seconds,
  },
  zUpdateChatSettingRequest: {
    auto_multiple_title_generation_max_tokens:
      zChatTitleGenerationSettings.shape.auto_multiple_title_generation_max_tokens,
    title_generation_context_max_chars: zChatTitleGenerationSettings.shape.title_generation_context_max_chars,
  },
  zUpdateAttachmentsSettingRequest: {
    long_text_paste_auto_attach_threshold_bytes:
      zUpdateAttachmentsSettingRequest.shape.long_text_paste_auto_attach_threshold_bytes,
  },
  zNotificationSettingsUpdate: {
    "notification_settings.history_max_items": zNotificationSettingsUpdate.shape.history_max_items,
  },
  zUserMediaCleanupPolicy: { "media_cleanup_policy.delayed_seconds": zUserMediaCleanupPolicy.shape.delayed_seconds },
};

const fieldSchemaFor = (contract: string, field: string): ZodType => {
  const contractFields = fieldSchemasByContract[contract];
  if (!contractFields) {
    throw new Error(`Unsupported settings constraint contract: ${contract}`);
  }
  const schema = contractFields[field];
  if (!schema) {
    throw new Error(`Unsupported settings constraint field: ${contract}.${field}`);
  }
  return schema;
};

describe("settings input constraint fixture", () => {
  it("keeps the title context control on the generated range and default", () => {
    const fixture = settingsInputConstraintFixtures.find(
      (candidate) => candidate.field === "title_generation_context_max_chars",
    );
    expect(fixture).toBeDefined();
    expect(fixture).toMatchObject({
      min: USER_SETTING_INPUT_CONSTRAINTS.title_generation_context_max_chars.min,
      max: USER_SETTING_INPUT_CONSTRAINTS.title_generation_context_max_chars.max,
      defaultValue: USER_SETTING_DEFAULTS.settings.chat.title_generation.title_generation_context_max_chars,
    });
  });

  it("keeps the reviewed target and exclusion inventories closed", () => {
    const fields = settingsInputConstraintFixtures.map(({ surface, field }) => `${surface}.${field}`);
    expect(fields).toHaveLength(37);
    expect(new Set(fields)).toHaveLength(fields.length);
    const excludedFields = new Set<string>(settingsInputConstraintExcludedFields);
    expect(fields.some((field) => excludedFields.has(field))).toBe(false);
  });

  it.each(settingsInputConstraintFixtures)("keeps $surface $field on its generated boundary", (fixture) => {
    const schema = fieldSchemaFor(fixture.contract, fixture.field);

    for (const value of fixture.invalidValues) {
      expect(schema.safeParse(value).success, `${fixture.field} should reject ${value}`).toBe(false);
    }
    for (const value of fixture.validValues) {
      expect(schema.safeParse(value).success, `${fixture.field} should accept ${value}`).toBe(true);
    }
    if (fixture.defaultValue !== undefined) {
      expect(schema.safeParse(undefined)).toMatchObject({ success: true, data: fixture.defaultValue });
    }
    if (fixture.acceptsNull) {
      expect(schema.safeParse(null).success, `${fixture.field} should accept null`).toBe(true);
    }
  });
});
