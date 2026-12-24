import { act, renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { z } from "zod";
import type { UserSetting } from "@/hooks/useUserSetting";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import { trustedByteSize } from "@/types/semantic-types.gen";
import { useSettingRegionForm } from "./useSettingRegionForm";

vi.mock("react-i18next", () => ({
  useTranslation: () => ({ t: (key: string) => key }),
}));

vi.mock("@/features/notifications/NotificationProvider", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/features/notifications/NotificationProvider")>();
  return {
    ...actual,
    useNotificationActions: () => ({ notify: vi.fn() }),
  };
});

const buildSetting = (
  retentionHours: number,
  timezone: "UTC" | "localtime" = "localtime",
  showGenerationTime = true,
): UserSetting => ({
  ...USER_SETTING_DEFAULTS,
  temporary_attachment_retention_hours: retentionHours,
  message_text_max_bytes: trustedByteSize(307200),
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
        session_open_scroll_position: USER_SETTING_DEFAULTS.settings.chat.session_display.session_open_scroll_position,
        show_generation_time: showGenerationTime,
        keep_generation_time_after_completion: false,
        show_session_message_count: false,
        show_session_preview: false,
      },
      export: {
        chat_export_format: "json",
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
});
const buildDraft = (setting: UserSetting) => ({
  retentionHours: setting.temporary_attachment_retention_hours,
});

describe("useSettingRegionForm", () => {
  it("keeps a dirty tab-local draft when the provider receives another saved snapshot", () => {
    const { result, rerender } = renderHook(
      ({ setting }) =>
        useSettingRegionForm({
          setting,
          buildDraft,
          schema: z.object({ timezone: z.string() }),
          save: vi.fn(),
          savedDraftFromResult: (_result, submitted) => submitted,
        }),
      {
        initialProps: { setting: buildSetting(1) },
      },
    );

    act(() => {
      result.current.updateDraft("retentionHours", 2);
    });
    expect(result.current.isDirty).toBe(true);

    rerender({ setting: buildSetting(3) });

    expect(result.current.draft.retentionHours).toBe(2);
    expect(result.current.isDirty).toBe(true);
    expect(result.current.isFieldDirty("retentionHours")).toBe(true);
  });

  it("updates a clean field while preserving a different dirty field from a refreshed setting", () => {
    const buildRegionDraft = (setting: UserSetting) => ({
      retentionHours: setting.temporary_attachment_retention_hours,
      showGenerationTime: Boolean(setting.settings.chat.session_display.show_generation_time),
    });
    const { result, rerender } = renderHook(
      ({ setting }) =>
        useSettingRegionForm({
          setting,
          buildDraft: buildRegionDraft,
          schema: z.object({ retentionHours: z.number(), timezone: z.string() }),
          save: vi.fn(),
          savedDraftFromResult: (_result, submitted) => submitted,
        }),
      { initialProps: { setting: buildSetting(1, "UTC", true) } },
    );

    act(() => result.current.updateDraft("retentionHours", 2));
    rerender({ setting: buildSetting(3, "UTC", false) });

    expect(result.current.draft).toEqual({ retentionHours: 2, showGenerationTime: false });
    expect(result.current.isFieldDirty("retentionHours")).toBe(true);
    expect(result.current.isFieldDirty("showGenerationTime")).toBe(false);
  });

  it("includes another tab's clean field value in the payload when saving a local edit", async () => {
    const buildRegionDraft = (setting: UserSetting) => ({
      retentionHours: setting.temporary_attachment_retention_hours,
      showGenerationTime: Boolean(setting.settings.chat.session_display.show_generation_time),
    });
    const save = vi.fn(async (draft: { retentionHours: number; showGenerationTime: boolean }) =>
      buildSetting(draft.retentionHours, "UTC", draft.showGenerationTime),
    );
    const { result, rerender } = renderHook(
      ({ setting }) =>
        useSettingRegionForm({
          setting,
          buildDraft: buildRegionDraft,
          schema: z.object({ retentionHours: z.number(), showGenerationTime: z.boolean() }),
          save,
          savedDraftFromResult: (saved) => buildRegionDraft(saved),
        }),
      { initialProps: { setting: buildSetting(1, "UTC", true) } },
    );

    act(() => result.current.updateDraft("retentionHours", 2));
    rerender({ setting: buildSetting(1, "UTC", false) });
    expect(result.current.draft).toEqual({ retentionHours: 2, showGenerationTime: false });

    await act(async () => result.current.handleSave());

    expect(save).toHaveBeenCalledWith({ retentionHours: 2, showGenerationTime: false });
  });

  it("uses the saved response as baseline and keeps edits made while the request is pending", async () => {
    let resolveSave: ((setting: UserSetting) => void) | undefined;
    const initialSetting = buildSetting(1, "UTC", true);
    const buildRegionDraft = (setting: UserSetting) => ({
      retentionHours: setting.temporary_attachment_retention_hours,
      showGenerationTime: Boolean(setting.settings.chat.session_display.show_generation_time),
    });
    const savedDraftFromResult = vi.fn(
      (saved: UserSetting, _submitted: { retentionHours: number; showGenerationTime: boolean }) =>
        buildRegionDraft(saved),
    );
    const { result } = renderHook(() =>
      useSettingRegionForm({
        setting: initialSetting,
        buildDraft: buildRegionDraft,
        schema: z.object({ retentionHours: z.number(), showGenerationTime: z.boolean() }),
        save: () => new Promise<UserSetting>((resolve) => (resolveSave = resolve)),
        savedDraftFromResult,
      }),
    );
    act(() => result.current.updateDraft("retentionHours", 2));
    expect(result.current.draft.retentionHours).toBe(2);
    let savePromise: Promise<void> | undefined;
    act(() => {
      savePromise = result.current.handleSave();
      result.current.updateDraft("showGenerationTime", false);
    });

    await act(async () => {
      resolveSave?.(buildSetting(10, "UTC", true));
      await savePromise;
    });

    expect(savedDraftFromResult).toHaveBeenCalledOnce();
    expect(savedDraftFromResult.mock.results[0]?.value).toEqual({ retentionHours: 10, showGenerationTime: true });
    expect(result.current.draft).toEqual({ retentionHours: 10, showGenerationTime: false });
    expect(result.current.isFieldDirty("retentionHours")).toBe(false);
    expect(result.current.isFieldDirty("showGenerationTime")).toBe(true);
  });
});
