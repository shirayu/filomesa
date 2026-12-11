import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useDateTime } from "./datetime";

vi.mock("@/hooks/useUserSetting", () => ({
  useUserSetting: vi.fn(),
}));

import { useUserSetting } from "@/hooks/useUserSetting";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import { trustedByteSize } from "@/types/semantic-types.gen";

const mockUseUserSetting = vi.mocked(useUserSetting);

const makeSetting = (timezone: "UTC" | "localtime") => ({
  setting: {
    settings: {
      display: { timezone },
      chat: {
        title_generation: {
          auto_title_generation_enabled: true,
          title_generation_media_enabled: false,
          title_generation_model_enabled: false,
          title_generation_model_id: null,
          auto_title_generation_prompt: "",
          auto_multiple_title_generation_prompt: "",
          auto_multiple_title_generation_max_tokens: 2000,
          title_generation_context_max_chars: 3000,
        },
        composer_text_draft_persistence_enabled: true,
        session_display: {
          session_open_scroll_position:
            USER_SETTING_DEFAULTS.settings.chat.session_display.session_open_scroll_position,
          show_generation_time: true,
          keep_generation_time_after_completion: false,
          show_session_message_count: false,
          show_session_preview: false,
        },
        export: {
          chat_export_format: "toml" as const,
          chat_export_scope: USER_SETTING_DEFAULTS.settings.chat.export.chat_export_scope,
          chat_export_include_media: false,
        },
        chat_model_view: USER_SETTING_DEFAULTS.settings.chat.chat_model_view,
        chat_parameter_view: USER_SETTING_DEFAULTS.settings.chat.chat_parameter_view,
        reasoning_effort_default: null,
        auto_save_workflow_execution_history_enabled:
          USER_SETTING_DEFAULTS.settings.chat.auto_save_workflow_execution_history_enabled,
      },
      attachments: {
        long_text_paste_auto_attach_threshold_bytes: trustedByteSize(3072),
        client_image_resize_enabled: true,
      },
      notifications: {
        notification_settings: {
          show_success_toasts: true,
          show_info_toasts: true,
          record_success_history: false,
          record_info_history: false,
          workflow_notifications_enabled: true,
          save_error_context: true,
          history_max_items: 50,
        },
      },
      media_cleanup: USER_SETTING_DEFAULTS.settings.media_cleanup,
      model_runtime: { default_model: null },
    },
    model_preferences: null,
    message_text_max_bytes: trustedByteSize(307_200),
    temporary_attachment_retention_hours: 24,
  },
  syncSetting: vi.fn(),
  reloadSetting: vi.fn(),
  enqueueChatModelViewPatch: vi.fn(),
  isLoading: false,
});

describe("useDateTime", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  describe("formatDisplay", () => {
    it("formats date as UTC string when timezone is UTC", () => {
      mockUseUserSetting.mockReturnValue(makeSetting("UTC"));
      const { result } = renderHook(() => useDateTime());

      const formatted = result.current.formatDisplay("2024-06-15T10:30:00Z");

      expect(formatted).toBe("2024-06-15 10:30:00 UTC");
    });

    it("formats date as locale string when timezone is localtime", () => {
      mockUseUserSetting.mockReturnValue(makeSetting("localtime"));
      const { result } = renderHook(() => useDateTime());

      const formatted = result.current.formatDisplay("2024-06-15T10:30:00Z");

      expect(typeof formatted).toBe("string");
      expect(formatted.length).toBeGreaterThan(0);
      expect(formatted).not.toContain("UTC");
    });
  });

  describe("toInputValue", () => {
    it("returns UTC datetime-local format when timezone is UTC", () => {
      mockUseUserSetting.mockReturnValue(makeSetting("UTC"));
      const { result } = renderHook(() => useDateTime());

      const value = result.current.toInputValue("2024-06-15T10:30:00Z");

      expect(value).toBe("2024-06-15T10:30");
    });

    it("returns local datetime-local format when timezone is localtime", () => {
      mockUseUserSetting.mockReturnValue(makeSetting("localtime"));
      const { result } = renderHook(() => useDateTime());

      const value = result.current.toInputValue("2024-06-15T10:30:00Z");

      expect(value).toMatch(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/);
    });
  });

  describe("fromInputValue", () => {
    it("parses UTC datetime-local input and returns ISO string when timezone is UTC", () => {
      mockUseUserSetting.mockReturnValue(makeSetting("UTC"));
      const { result } = renderHook(() => useDateTime());

      const iso = result.current.fromInputValue("2024-06-15T10:30");

      expect(iso).toBe("2024-06-15T10:30:00.000Z");
    });

    it("treats input without Z suffix as UTC when timezone is UTC", () => {
      mockUseUserSetting.mockReturnValue(makeSetting("UTC"));
      const { result } = renderHook(() => useDateTime());

      const iso = result.current.fromInputValue("2024-01-01T00:00");

      expect(iso).toBe("2024-01-01T00:00:00.000Z");
    });

    it("does not double-append Z when input already has Z suffix and timezone is UTC", () => {
      mockUseUserSetting.mockReturnValue(makeSetting("UTC"));
      const { result } = renderHook(() => useDateTime());

      const iso = result.current.fromInputValue("2024-06-15T10:30:00Z");

      expect(iso).toBe("2024-06-15T10:30:00.000Z");
    });

    it("parses local time and returns UTC ISO string when timezone is localtime", () => {
      mockUseUserSetting.mockReturnValue(makeSetting("localtime"));
      const { result } = renderHook(() => useDateTime());

      const iso = result.current.fromInputValue("2024-06-15T10:30");

      expect(iso).toMatch(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/);
    });
  });

  describe("timezone", () => {
    it("exposes UTC timezone from setting", () => {
      mockUseUserSetting.mockReturnValue(makeSetting("UTC"));
      const { result } = renderHook(() => useDateTime());

      expect(result.current.timezone).toBe("UTC");
    });

    it("exposes localtime timezone from setting", () => {
      mockUseUserSetting.mockReturnValue(makeSetting("localtime"));
      const { result } = renderHook(() => useDateTime());

      expect(result.current.timezone).toBe("localtime");
    });
  });
});
