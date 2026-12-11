import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type { UserSettingExportResponse } from "@/types/api/types.gen";
import { trustedByteSize } from "@/types/semantic-types.gen";
import { useSettingImport } from "./useSettingImport";

const { mockNotify, mockReportOperationFailure, mockMutations } = vi.hoisted(() => ({
  mockNotify: vi.fn(),
  mockReportOperationFailure: vi.fn(),
  mockMutations: {
    updateDisplaySetting: vi.fn().mockResolvedValue(undefined),
    updateChatSetting: vi.fn().mockResolvedValue(undefined),
    updateAttachmentsSetting: vi.fn().mockResolvedValue(undefined),
    updateNotificationsSetting: vi.fn().mockResolvedValue(undefined),
    updateMediaCleanupSetting: vi.fn().mockResolvedValue(undefined),
    updateModelRuntimeSetting: vi.fn().mockResolvedValue(undefined),
    updateModelUserMetadata: vi.fn().mockResolvedValue(undefined),
  },
}));

vi.mock("react-i18next", () => ({
  useTranslation: () => ({ t: (key: string) => key }),
}));
vi.mock("@/hooks/useNotifications", () => ({
  useNotificationActions: () => ({ notify: mockNotify, reportOperationFailure: mockReportOperationFailure }),
}));
vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({ handleError: mockReportOperationFailure }),
}));
vi.mock("@/hooks/useSettingMutations", () => ({
  useSettingMutations: () => mockMutations,
}));

const validEnvelope: UserSettingExportResponse = {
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

describe("useSettingImport", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("reports a validationError outcome without calling any region mutation on invalid JSON", async () => {
    const { result } = renderHook(() => useSettingImport());

    await result.current.importFromFileContent("not json");

    await waitFor(() => {
      expect(result.current.outcome?.kind).toBe("validationError");
    });
    expect(mockMutations.updateDisplaySetting).not.toHaveBeenCalled();
    expect(mockReportOperationFailure).toHaveBeenCalledOnce();
  });

  it("rejects an unversioned envelope without calling any region mutation", async () => {
    const { result } = renderHook(() => useSettingImport());
    const { schema_version: _schemaVersion, ...unversionedEnvelope } = validEnvelope;

    await act(async () => {
      await result.current.importFromFileContent(JSON.stringify(unversionedEnvelope));
    });

    await waitFor(() => {
      expect(result.current.outcome?.kind).toBe("validationError");
    });
    expect(mockMutations.updateDisplaySetting).not.toHaveBeenCalled();
    expect(mockMutations.updateChatSetting).not.toHaveBeenCalled();
    expect(mockReportOperationFailure).toHaveBeenCalledOnce();
  });

  it("applies a valid envelope and reports an applied outcome with no failures", async () => {
    const { result } = renderHook(() => useSettingImport());

    await result.current.importFromFileContent(JSON.stringify(validEnvelope));

    await waitFor(() => {
      expect(result.current.outcome?.kind).toBe("applied");
    });
    if (result.current.outcome?.kind !== "applied") throw new Error("expected applied outcome");
    expect(result.current.outcome.summary.failedRegions).toEqual([]);
    expect(mockNotify).toHaveBeenCalledWith(expect.objectContaining({ level: "success" }));
    expect(mockReportOperationFailure).not.toHaveBeenCalled();
  });

  it("reports a partial-failure outcome and a notification failure when a region PUT rejects", async () => {
    mockMutations.updateNotificationsSetting.mockRejectedValueOnce(new Error("rejected"));
    const { result } = renderHook(() => useSettingImport());

    await result.current.importFromFileContent(JSON.stringify(validEnvelope));

    await waitFor(() => {
      expect(result.current.outcome?.kind).toBe("applied");
    });
    if (result.current.outcome?.kind !== "applied") throw new Error("expected applied outcome");
    expect(result.current.outcome.summary.succeededRegions).toEqual([
      "display",
      "chat",
      "attachments",
      "mediaCleanup",
      "modelRuntime",
      "modelLibrary",
    ]);
    expect(result.current.outcome.summary.failedRegions).toEqual(["notifications"]);
    expect(mockMutations.updateMediaCleanupSetting).toHaveBeenCalledOnce();
    expect(mockReportOperationFailure).toHaveBeenCalledOnce();
    expect(mockNotify).not.toHaveBeenCalled();
  });
});
