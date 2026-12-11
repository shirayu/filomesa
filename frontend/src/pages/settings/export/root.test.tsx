import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render } from "@/test/utils/test-utils";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type { UserSettingExportResponse } from "@/types/api/types.gen";
import { trustedByteSize } from "@/types/semantic-types.gen";
import { SettingsExportPage } from "./root";

const { mockNotify, mockHandleError, mockExport, mockDownloadSettingExport } = vi.hoisted(() => ({
  mockNotify: vi.fn(),
  mockHandleError: vi.fn(),
  mockExport: vi.fn(),
  mockDownloadSettingExport: vi.fn(),
}));

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));
vi.mock("@/hooks/usePageTitle", () => ({ usePageTitle: vi.fn() }));
vi.mock("@/hooks/useNotifications", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/hooks/useNotifications")>()),
  useNotificationActions: () => ({ notify: mockNotify }),
}));
vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({ handleError: mockHandleError }),
}));
vi.mock("@/types/api", () => ({
  exportUserSettingsApiUsersMeSettingsExportGet: (...args: unknown[]) => mockExport(...args),
}));
vi.mock("@/features/settings/user/importExport/exportSettingFile", () => ({
  downloadSettingExport: (...args: unknown[]) => mockDownloadSettingExport(...args),
}));

const envelope: UserSettingExportResponse = {
  schema_version: 3,
  settings: {
    display: { timezone: "UTC" },
    chat: {
      title_generation: {
        auto_title_generation_enabled: true,
        title_generation_media_enabled: false,
        title_generation_model_enabled: false,
        title_generation_model_id: null,
        auto_title_generation_prompt: "prompt",
        auto_multiple_title_generation_prompt: "multi-prompt",
        auto_multiple_title_generation_max_tokens: 2000,
        title_generation_context_max_chars: 3000,
      },
      composer_text_draft_persistence_enabled: true,
      session_display: {
        session_open_scroll_position: "top",
        show_generation_time: true,
        keep_generation_time_after_completion: false,
        show_session_message_count: false,
        show_session_preview: false,
      },
      reasoning_effort_default: null,
      chat_model_view: USER_SETTING_DEFAULTS.settings.chat.chat_model_view,
      chat_parameter_view: USER_SETTING_DEFAULTS.settings.chat.chat_parameter_view,
      export: {
        chat_export_format: "toml",
        chat_export_scope: "full_tree",
        chat_export_include_media: false,
      },
    },
    attachments: {
      client_image_resize_enabled: true,
      long_text_paste_auto_attach_threshold_bytes: trustedByteSize(3072),
    },
    notifications: { notification_settings: USER_SETTING_DEFAULTS.settings.notifications.notification_settings },
    media_cleanup: { media_cleanup_policy: USER_SETTING_DEFAULTS.settings.media_cleanup.media_cleanup_policy },
    model_runtime: { default_model: null },
  },
};

describe("SettingsExportPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("downloads the export envelope and notifies success", async () => {
    mockExport.mockResolvedValue({ data: envelope });
    const user = userEvent.setup();

    render(<SettingsExportPage />);
    await user.click(screen.getByTestId("setting-export-trigger"));

    expect(mockDownloadSettingExport).toHaveBeenCalledWith(envelope);
    expect(mockNotify).toHaveBeenCalledWith(expect.objectContaining({ level: "success" }));
    expect(mockHandleError).not.toHaveBeenCalled();
  });

  it("reports an operation failure and does not download when the export request fails", async () => {
    mockExport.mockRejectedValue(new Error("network error"));
    const user = userEvent.setup();

    render(<SettingsExportPage />);
    await user.click(screen.getByTestId("setting-export-trigger"));

    expect(mockDownloadSettingExport).not.toHaveBeenCalled();
    expect(mockHandleError).toHaveBeenCalledWith(
      expect.any(Error),
      "userSettings.exportImport.export.messages.failure",
    );
    expect(mockNotify).not.toHaveBeenCalled();
  });
});
