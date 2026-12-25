import type {
  ChatStreamingSettingsResponse,
  MaintenanceSettingsResponse,
  SystemSettingsResponse,
} from "@/types/api/types.gen";
import {
  zExportLimitSettingsResponse,
  zLiteLlmCatalogSettings,
  zMediaSettingsResponse,
  zSystemSettingsResponse,
} from "@/types/api/zod.gen";
import { trustedByteSize, trustedDurationSeconds } from "@/types/semantic-types.gen";

/**
 * Shared literal fixture for MaintenanceSettingsResponse, used by tests that
 * build a full SystemSettingsResponse mock. Kept independent from the
 * backend response builder so it does not self-validate the contract it is
 * mocking; values are arbitrary but internally consistent placeholders.
 */
export const mockMaintenanceSettingsResponse = (): MaintenanceSettingsResponse => ({
  enabled: true,
  shutdown_grace_seconds: trustedDurationSeconds(30),
  export_job_heartbeat_interval_seconds: trustedDurationSeconds(30),
  export_job_stale_after_seconds: trustedDurationSeconds(180),
  image_transformer: {
    max_workers: 4,
    queue_limit: 100,
    acquire_timeout: 5,
    transform_timeout: 30,
  },
  password_hasher: {
    max_workers: 4,
    queue_limit: 100,
    acquire_timeout: 5,
    call_timeout: 5,
  },
  cleanup_old_sessions: {
    enabled: true,
    interval_seconds: trustedDurationSeconds(3600),
    startup_delay_seconds: trustedDurationSeconds(60),
    timeout_seconds: trustedDurationSeconds(300),
    batch_limit: 100,
    retention_days: 30,
  },
  cleanup_expired_pending_media: {
    enabled: true,
    interval_seconds: trustedDurationSeconds(3600),
    startup_delay_seconds: trustedDurationSeconds(60),
    timeout_seconds: trustedDurationSeconds(300),
    pending_retention_seconds: trustedDurationSeconds(3600),
    page_limit: 100,
    expired_pending_warning_threshold: 1000,
  },
  scan_media_integrity: {
    enabled: true,
    interval_seconds: trustedDurationSeconds(3600),
    startup_delay_seconds: trustedDurationSeconds(60),
    timeout_seconds: trustedDurationSeconds(300),
    scan_max_pages: 10,
    page_limit: 100,
  },
  cleanup_orphaned_media: {
    enabled: true,
    interval_seconds: trustedDurationSeconds(3600),
    startup_delay_seconds: trustedDurationSeconds(60),
    timeout_seconds: trustedDurationSeconds(300),
    candidate_page_limit: 100,
    claim_batch_limit: 200,
    claim_retry_seconds: trustedDurationSeconds(900),
    orphaned_warning_threshold: 500,
  },
  cleanup_expired_temporary_assets: {
    enabled: true,
    interval_seconds: trustedDurationSeconds(3600),
    startup_delay_seconds: trustedDurationSeconds(60),
    timeout_seconds: trustedDurationSeconds(300),
    batch_size: 100,
  },
  cleanup_expired_browser_check_users: {
    enabled: true,
    interval_seconds: trustedDurationSeconds(14400),
    startup_delay_seconds: trustedDurationSeconds(180),
    timeout_seconds: trustedDurationSeconds(600),
    batch_size: 100,
  },
  cleanup_expired_runtime_records: {
    enabled: false,
    interval_seconds: trustedDurationSeconds(3600),
    startup_delay_seconds: trustedDurationSeconds(240),
    timeout_seconds: trustedDurationSeconds(300),
    batch_limit: 500,
    device_info_retention_days: null,
    model_lease_retention_days: null,
    auth_session_retention_days: null,
  },
  model_lease_scheduler: {
    enabled: true,
    interval_seconds: trustedDurationSeconds(60),
    startup_delay_seconds: trustedDurationSeconds(10),
    timeout_seconds: trustedDurationSeconds(30),
  },
});

export const mockChatStreamingSettingsResponse = (): ChatStreamingSettingsResponse => ({
  abort_persist_timeout_seconds: trustedDurationSeconds(5),
});

/** Fields the API always sends but that fixtures may omit; they are filled from the generated schema defaults. */
type DefaultedSettingsKey = "media" | "export" | "media_cleanup_policy" | "model_selector" | "llm_catalog";
type FilledSettingsKey = DefaultedSettingsKey | "maintenance" | "chat_streaming";

/** Merge a partial SystemSettingsResponse with valid maintenance, chat streaming and defaulted-field fixtures. */
export const withMockMaintenance = <
  T extends Omit<SystemSettingsResponse, FilledSettingsKey> &
    Partial<Pick<SystemSettingsResponse, DefaultedSettingsKey>>,
>(
  base: T,
): Omit<T, DefaultedSettingsKey> &
  Pick<SystemSettingsResponse, DefaultedSettingsKey | "maintenance" | "chat_streaming"> => ({
  media: zMediaSettingsResponse.parse({}),
  export: zExportLimitSettingsResponse.parse({}),
  media_cleanup_policy: zSystemSettingsResponse.shape.media_cleanup_policy.parse(undefined),
  model_selector: { context_window_overrides: [] },
  llm_catalog: zLiteLlmCatalogSettings.parse({}),
  ...base,
  maintenance: mockMaintenanceSettingsResponse(),
  chat_streaming: mockChatStreamingSettingsResponse(),
});

export const mockSystemSettingsResponse = (): SystemSettingsResponse =>
  withMockMaintenance({
    cors: { origins: ["*"], credentials: false, methods: ["GET", "POST"], headers: ["Content-Type"] },
    logging: { level: "INFO", format: "%(asctime)s - %(name)s - %(levelname)s - %(message)s" },
    llm_provider: {
      provider_type: "openai_compatible",
      base_url: "http://localhost:11434",
      api_key: "test-key",
      timeout_seconds: trustedDurationSeconds(60),
      model_management_url: "",
      stream_first_token_timeout_seconds: trustedDurationSeconds(60),
      stream_inter_chunk_timeout_seconds: trustedDurationSeconds(30),
    },
    database: { drivername: "postgresql+asyncpg", host: "localhost", port: 5432, database: "filomesa" },
    auth: {
      access_session_expire_seconds: trustedDurationSeconds(3600),
      refresh_token_expire_seconds: trustedDurationSeconds(2592000),
      cookie_secure: true,
      cookie_same_site: "lax",
      cookie_domain: null,
    },
    security: { x_content_type_options: "nosniff", referrer_policy: "same-origin", content_security_policy: "" },
    export: {
      zip_max_sessions: 30,
      zip_max_media_total_bytes: trustedByteSize(500 * 1024 * 1024),
      zip_import_max_archive_bytes: trustedByteSize(100 * 1024 * 1024),
      zip_import_max_uncompressed_bytes: trustedByteSize(500 * 1024 * 1024),
      zip_import_max_members: 1000,
      export_job_retention_seconds: trustedDurationSeconds(86400),
      export_job_max_archive_bytes: trustedByteSize(2 * 1024 * 1024 * 1024),
    },
  });
