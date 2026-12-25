import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ROUTES } from "@/constants/routes.gen";
import { useSystemSettings } from "@/hooks/resources/useSettings";
import { maintenanceSettingsInputConstraintFixtures } from "@/test/utils/settings-input-constraints.maintenance.fixture";
import { mockSystemSettingsResponse } from "@/test/utils/system-settings-fixture";
import { createMockQueryError, createMockQueryLoading, createMockQuerySuccess, render } from "@/test/utils/test-utils";
import type { HttpValidationError, MaintenanceSettingsResponse, SystemSettingsResponse } from "@/types/api/types.gen";
import { trustedByteSize, trustedDurationSeconds } from "@/types/semantic-types.gen";
import { AdminMaintenanceSettingsPage } from "./maintenance-settings";

const mockChatStreamingMutateAsync = vi.hoisted(() => vi.fn());
const mockMaintenanceMutateAsync = vi.hoisted(() => vi.fn());

vi.mock("@/hooks/resources/useSettings", () => ({
  useSystemSettings: vi.fn(),
  useUpdateMaintenanceSettings: vi.fn(() => ({
    isPending: false,
    mutate: vi.fn(),
    mutateAsync: mockMaintenanceMutateAsync,
  })),
  useUpdateChatStreamingSettings: vi.fn(() => ({
    isPending: false,
    mutate: vi.fn(),
    mutateAsync: mockChatStreamingMutateAsync,
  })),
}));

vi.mock("@/hooks/usePageTitle", () => ({
  usePageTitle: vi.fn(),
}));

const maintenanceSettings: MaintenanceSettingsResponse = {
  enabled: true,
  shutdown_grace_seconds: trustedDurationSeconds(101),
  export_job_heartbeat_interval_seconds: trustedDurationSeconds(120),
  export_job_stale_after_seconds: trustedDurationSeconds(180),
  image_transformer: {
    max_workers: 102,
    queue_limit: 103,
    acquire_timeout: 104,
    transform_timeout: 105,
  },
  password_hasher: {
    max_workers: 106,
    queue_limit: 107,
    acquire_timeout: 108,
    call_timeout: 109,
  },
  cleanup_old_sessions: {
    enabled: false,
    interval_seconds: trustedDurationSeconds(110),
    startup_delay_seconds: trustedDurationSeconds(111),
    timeout_seconds: trustedDurationSeconds(112),
    batch_limit: 113,
    retention_days: 114,
  },
  cleanup_expired_pending_media: {
    enabled: true,
    interval_seconds: trustedDurationSeconds(115),
    startup_delay_seconds: trustedDurationSeconds(116),
    timeout_seconds: trustedDurationSeconds(117),
    pending_retention_seconds: trustedDurationSeconds(118),
    page_limit: 119,
    expired_pending_warning_threshold: 120,
  },
  scan_media_integrity: {
    enabled: false,
    interval_seconds: trustedDurationSeconds(121),
    startup_delay_seconds: trustedDurationSeconds(122),
    timeout_seconds: trustedDurationSeconds(123),
    scan_max_pages: 124,
    page_limit: 125,
  },
  cleanup_orphaned_media: {
    enabled: true,
    interval_seconds: trustedDurationSeconds(126),
    startup_delay_seconds: trustedDurationSeconds(127),
    timeout_seconds: trustedDurationSeconds(128),
    candidate_page_limit: 129,
    claim_batch_limit: 130,
    claim_retry_seconds: trustedDurationSeconds(131),
    orphaned_warning_threshold: 132,
  },
  cleanup_expired_temporary_assets: {
    enabled: false,
    interval_seconds: trustedDurationSeconds(133),
    startup_delay_seconds: trustedDurationSeconds(134),
    timeout_seconds: trustedDurationSeconds(135),
    batch_size: 136,
  },
  cleanup_expired_browser_check_users: {
    enabled: true,
    interval_seconds: trustedDurationSeconds(140),
    startup_delay_seconds: trustedDurationSeconds(141),
    timeout_seconds: trustedDurationSeconds(142),
    batch_size: 143,
  },
  cleanup_expired_runtime_records: {
    enabled: true,
    interval_seconds: trustedDurationSeconds(144),
    startup_delay_seconds: trustedDurationSeconds(145),
    timeout_seconds: trustedDurationSeconds(146),
    batch_limit: 147,
    device_info_retention_days: 148,
    model_lease_retention_days: 149,
    auth_session_retention_days: 150,
  },
  model_lease_scheduler: {
    enabled: true,
    interval_seconds: trustedDurationSeconds(137),
    startup_delay_seconds: trustedDurationSeconds(138),
    timeout_seconds: trustedDurationSeconds(139),
  },
};

const settings: SystemSettingsResponse = {
  cors: { origins: ["http://localhost:5173"], credentials: true, methods: ["GET"], headers: ["*"] },
  logging: { level: "INFO", format: "%(levelname)s" },
  llm_provider: {
    provider_type: "openai_compatible",
    base_url: "https://example.test/v1",
    api_key: "***",
    timeout_seconds: trustedDurationSeconds(30),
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
  security: {
    x_content_type_options: "nosniff",
    referrer_policy: "same-origin",
    content_security_policy: "default-src 'self'",
  },
  chat_streaming: { abort_persist_timeout_seconds: trustedDurationSeconds(5) },
  media: {
    client_image_resize_policy: "user_configurable",
    active_client_image_resize_policy: "user_configurable",
    client_image_resize_apply_state: "applied",
    client_image_resize_max_side_px: 2048,
    active_client_image_resize_max_side_px: 2048,
    client_image_resize_max_bytes: trustedByteSize(2097152),
    active_client_image_resize_max_bytes: trustedByteSize(2097152),
    client_image_resize_avif_quality_ratio: 0.85,
    active_client_image_resize_avif_quality_ratio: 0.85,
    client_image_resize_strategy_apply_state: "applied",
    small_image_quality_threshold_bytes: trustedByteSize(153600),
    active_small_image_quality_threshold_bytes: trustedByteSize(153600),
    small_image_quality: 95,
    active_small_image_quality: 95,
    small_image_quality_apply_state: "applied",
    message_text_max_bytes: trustedByteSize(2000),
    active_message_text_max_bytes: trustedByteSize(2000),
    message_text_apply_state: "applied",
  },
  export: mockSystemSettingsResponse().export,
  media_cleanup_policy: mockSystemSettingsResponse().media_cleanup_policy,
  model_selector: { context_window_overrides: [] },
  llm_catalog: { fetch_url: "https://example.test/catalog.json", ttl_seconds: trustedDurationSeconds(3600) },
  maintenance: maintenanceSettings,
};

const maintenanceInputFixtures = maintenanceSettingsInputConstraintFixtures;

function getInput(field: string) {
  const input = screen.getAllByRole("spinbutton").find((candidate) => candidate.getAttribute("id") === field);
  if (!input) throw new Error(`Missing numeric input: ${field}`);
  return input;
}

describe("admin maintenance settings page", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockChatStreamingMutateAsync.mockResolvedValue(settings);
    mockMaintenanceMutateAsync.mockResolvedValue(settings);
    vi.mocked(useSystemSettings).mockReturnValue(
      createMockQuerySuccess<SystemSettingsResponse | undefined, HttpValidationError>(settings),
    );
  });

  it("shows maintenance limits in their dedicated editable page", () => {
    render(<AdminMaintenanceSettingsPage />);

    expect(screen.getByRole("heading", { level: 1, name: "Maintenance Settings" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Maintenance Execution Limits" })).toBeInTheDocument();
    expect(screen.getByRole("spinbutton", { name: "Batch Limit" })).toHaveValue(113);
    expect(screen.queryByText("CORS Settings")).not.toBeInTheDocument();
  });

  it("renders every maintenance execution input", () => {
    render(<AdminMaintenanceSettingsPage />);

    expect(screen.getByRole("spinbutton", { name: "Batch Limit" })).toHaveValue(113);
    expect(screen.getByRole("spinbutton", { name: "Retention (days)" })).toHaveValue(114);
    expect(screen.getByRole("spinbutton", { name: "Pending Retention (seconds)" })).toHaveValue(118);
    expect(screen.getAllByRole("spinbutton")).toHaveLength(17);
    expect(screen.getByRole("button", { name: /save/i })).toBeDisabled();
  });

  it("renders loading, error, and empty states consistently", () => {
    vi.mocked(useSystemSettings).mockReturnValue(createMockQueryLoading<SystemSettingsResponse, HttpValidationError>());
    const loadingView = render(<AdminMaintenanceSettingsPage />);
    expect(screen.getByText("Loading...")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Admin Dashboard" })).toHaveAttribute("href", ROUTES.ADMIN_ROOT);
    loadingView.unmount();

    vi.mocked(useSystemSettings).mockReturnValue(
      createMockQueryError<SystemSettingsResponse, HttpValidationError>({
        detail: [{ loc: [], msg: "boom", type: "value_error" }],
      }),
    );
    const errorView = render(<AdminMaintenanceSettingsPage />);
    expect(screen.getByText("Error loading settings: boom")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Admin Dashboard" })).toHaveAttribute("href", ROUTES.ADMIN_ROOT);
    errorView.unmount();

    vi.mocked(useSystemSettings).mockReturnValue(
      createMockQuerySuccess<SystemSettingsResponse | undefined, HttpValidationError>(undefined),
    );
    render(<AdminMaintenanceSettingsPage />);
    expect(screen.getByText("No settings data available")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Admin Dashboard" })).toHaveAttribute("href", ROUTES.ADMIN_ROOT);
  });

  it("saves only the maintenance payload and keeps chat streaming out of its draft", async () => {
    const user = userEvent.setup();
    render(<AdminMaintenanceSettingsPage />);

    fireEvent.change(screen.getByRole("spinbutton", { name: "Batch Limit" }), { target: { value: "17" } });
    await user.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => expect(mockMaintenanceMutateAsync).toHaveBeenCalledOnce());
    expect(mockMaintenanceMutateAsync).toHaveBeenCalledWith({
      cleanup_old_sessions: { batch_limit: 17, retention_days: 114 },
      cleanup_expired_pending_media: {
        pending_retention_seconds: 118,
        page_limit: 119,
        expired_pending_warning_threshold: 120,
      },
      scan_media_integrity: { scan_max_pages: 124, page_limit: 125 },
      cleanup_orphaned_media: {
        candidate_page_limit: 129,
        claim_batch_limit: 130,
        claim_retry_seconds: 131,
        orphaned_warning_threshold: 132,
      },
      cleanup_expired_temporary_assets: { batch_size: 136 },
      cleanup_expired_browser_check_users: { batch_size: 143 },
      cleanup_expired_runtime_records: {
        batch_limit: 147,
        device_info_retention_days: 148,
        model_lease_retention_days: 149,
        auth_session_retention_days: 150,
      },
    });
    expect(mockChatStreamingMutateAsync).not.toHaveBeenCalled();
  });

  it("rejects invalid maintenance values before calling the maintenance mutation", async () => {
    const user = userEvent.setup();
    render(<AdminMaintenanceSettingsPage />);

    const batchLimitInput = screen.getByRole("spinbutton", { name: "Batch Limit" });
    fireEvent.change(batchLimitInput, { target: { value: "0" } });
    await user.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => expect(screen.getByRole("button", { name: "Save" })).toBeDisabled());
    expect(screen.getByText(/too small/i)).toBeInTheDocument();
    expect(mockMaintenanceMutateAsync).not.toHaveBeenCalled();
  });

  it.each(maintenanceInputFixtures)("connects $field to the reviewed input boundary", (fixture) => {
    render(<AdminMaintenanceSettingsPage />);

    const input = getInput(fixture.field);
    expect(input).toHaveAttribute("min", String(fixture.min));
    expect(input).toHaveAttribute("step", String(fixture.step));
    if (fixture.max === undefined) {
      expect(input).not.toHaveAttribute("max");
    } else {
      expect(input).toHaveAttribute("max", String(fixture.max));
    }
  });

  it.each(maintenanceInputFixtures)("blocks invalid $field values before mutation", async (fixture) => {
    const user = userEvent.setup();
    render(<AdminMaintenanceSettingsPage />);

    fireEvent.change(getInput(fixture.field), { target: { value: String(fixture.invalidValues[0]) } });
    await user.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => expect(screen.getByRole("button", { name: "Save" })).toBeDisabled());
    expect(screen.getAllByRole("alert").length).toBeGreaterThan(0);
    expect(mockMaintenanceMutateAsync).not.toHaveBeenCalled();
    expect(mockChatStreamingMutateAsync).not.toHaveBeenCalled();
  });

  it("resets all 17 execution limits to the shipped defaults, leaving optional limits unset, without saving", async () => {
    const user = userEvent.setup();
    render(<AdminMaintenanceSettingsPage />);

    const resetButtons = screen.getAllByRole("button", { name: "Reset to default" });
    expect(resetButtons).toHaveLength(17);
    expect(screen.getAllByText("Default: not set")).toHaveLength(5);

    for (const button of resetButtons) {
      await user.click(button);
    }

    const expectedDefaults: Record<string, number | null> = {
      "cleanup_old_sessions.batch_limit": 100,
      "cleanup_old_sessions.retention_days": null,
      "cleanup_expired_pending_media.pending_retention_seconds": 86400,
      "cleanup_expired_pending_media.page_limit": 100,
      "cleanup_expired_pending_media.expired_pending_warning_threshold": 10,
      "scan_media_integrity.scan_max_pages": null,
      "scan_media_integrity.page_limit": 100,
      "cleanup_orphaned_media.candidate_page_limit": 100,
      "cleanup_orphaned_media.claim_batch_limit": 200,
      "cleanup_orphaned_media.claim_retry_seconds": 900,
      "cleanup_orphaned_media.orphaned_warning_threshold": 10,
      "cleanup_expired_temporary_assets.batch_size": 200,
      "cleanup_expired_browser_check_users.batch_size": 100,
      "cleanup_expired_runtime_records.batch_limit": 500,
      "cleanup_expired_runtime_records.device_info_retention_days": null,
      "cleanup_expired_runtime_records.model_lease_retention_days": null,
      "cleanup_expired_runtime_records.auth_session_retention_days": null,
    };
    for (const [field, expected] of Object.entries(expectedDefaults)) {
      expect(getInput(field), field).toHaveValue(expected);
    }
    expect(screen.queryByRole("button", { name: "Reset to default" })).not.toBeInTheDocument();
    expect(mockMaintenanceMutateAsync).not.toHaveBeenCalled();
  });
});
