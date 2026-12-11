import type { useUserSetting } from "@/hooks/useUserSetting";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import { trustedByteSize } from "@/types/semantic-types.gen";

export type SettingState = ReturnType<typeof useUserSetting>["setting"];

type SettingGroupOverrides = {
  display?: Partial<SettingState["settings"]["display"]>;
  chat?: Partial<SettingState["settings"]["chat"]>;
  attachments?: Partial<SettingState["settings"]["attachments"]>;
  notifications?: Partial<SettingState["settings"]["notifications"]>;
  media_cleanup?: Partial<SettingState["settings"]["media_cleanup"]>;
  model_runtime?: Partial<SettingState["settings"]["model_runtime"]>;
};

export const buildSetting = (
  overrides: Partial<Omit<SettingState, "settings">> & { settings?: SettingGroupOverrides } = {},
): SettingState => ({
  ...USER_SETTING_DEFAULTS,
  temporary_attachment_retention_hours: 24,
  ...overrides,
  settings: {
    display: { timezone: "localtime", ...overrides.settings?.display },
    chat: {
      title_generation: {
        auto_title_generation_enabled: false,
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
        show_generation_time: true,
        keep_generation_time_after_completion: false,
        show_session_message_count: false,
        show_session_preview: false,
      },
      export: {
        chat_export_format: "toml",
        chat_export_scope: USER_SETTING_DEFAULTS.settings.chat.export.chat_export_scope,
        chat_export_include_media: false,
      },
      chat_model_view: USER_SETTING_DEFAULTS.settings.chat.chat_model_view,
      chat_parameter_view: USER_SETTING_DEFAULTS.settings.chat.chat_parameter_view,
      reasoning_effort_default: null,
      auto_save_workflow_execution_history_enabled:
        USER_SETTING_DEFAULTS.settings.chat.auto_save_workflow_execution_history_enabled,
      ...overrides.settings?.chat,
    },
    attachments: {
      long_text_paste_auto_attach_threshold_bytes: trustedByteSize(3072),
      client_image_resize_enabled: true,
      ...overrides.settings?.attachments,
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
      ...overrides.settings?.notifications,
    },
    media_cleanup: { ...USER_SETTING_DEFAULTS.settings.media_cleanup, ...overrides.settings?.media_cleanup },
    model_runtime: { default_model: null, ...overrides.settings?.model_runtime },
  },
});
