import { describe, expect, it } from "vitest";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type { UserSettingExportResponse } from "@/types/api/types.gen";
import { trustedByteSize } from "@/types/semantic-types.gen";
import {
  toAttachmentsSettingRequest,
  toChatSettingRequest,
  toDisplaySettingRequest,
  toMediaCleanupSettingRequest,
  toModelRuntimeSettingRequest,
  toModelUserMetadataRequest,
  toNotificationsSettingRequest,
} from "./regionMapping";

const buildEnvelope = (
  overrides: {
    display?: Partial<UserSettingExportResponse["settings"]["display"]>;
    chat?: Partial<UserSettingExportResponse["settings"]["chat"]>;
    attachments?: Partial<UserSettingExportResponse["settings"]["attachments"]>;
    notifications?: Partial<UserSettingExportResponse["settings"]["notifications"]>;
    media_cleanup?: Partial<UserSettingExportResponse["settings"]["media_cleanup"]>;
    model_runtime?: Partial<UserSettingExportResponse["settings"]["model_runtime"]>;
    model_preferences?: UserSettingExportResponse["settings"]["model_preferences"];
    model_label_definitions?: UserSettingExportResponse["settings"]["model_label_definitions"];
    model_label_group_definitions?: UserSettingExportResponse["settings"]["model_label_group_definitions"];
  } = {},
): UserSettingExportResponse => ({
  schema_version: 3,
  settings: {
    display: { timezone: "UTC", ...overrides.display },
    chat: {
      title_generation: {
        auto_title_generation_enabled: true,
        title_generation_media_enabled: false,
        title_generation_model_enabled: false,
        title_generation_model_id: null,
        auto_title_generation_prompt: "prompt",
        auto_multiple_title_generation_prompt: "multi-prompt",
        auto_multiple_title_generation_max_tokens: 2000,
        title_generation_context_max_chars: 4500,
      },
      composer_text_draft_persistence_enabled: true,
      session_display: {
        session_open_scroll_position: "top",
        show_generation_time: true,
        keep_generation_time_after_completion: false,
        show_session_message_count: false,
        show_session_preview: false,
      },
      reasoning_effort_default: "high",
      chat_model_view: USER_SETTING_DEFAULTS.settings.chat.chat_model_view,
      chat_parameter_view: USER_SETTING_DEFAULTS.settings.chat.chat_parameter_view,
      export: {
        chat_export_format: "json",
        chat_export_scope: "full_tree",
        chat_export_include_media: false,
      },
      auto_save_workflow_execution_history_enabled:
        USER_SETTING_DEFAULTS.settings.chat.auto_save_workflow_execution_history_enabled,
      ...overrides.chat,
    },
    attachments: {
      client_image_resize_enabled: true,
      long_text_paste_auto_attach_threshold_bytes: trustedByteSize(3072),
      ...overrides.attachments,
    },
    notifications: {
      notification_settings: {
        show_success_toasts: true,
        show_info_toasts: false,
        record_success_history: true,
        record_info_history: false,
        workflow_notifications_enabled: true,
        save_error_context: false,
        history_max_items: 75,
      },
      ...overrides.notifications,
    },
    media_cleanup: {
      media_cleanup_policy: { mode: "immediate", delayed_seconds: null },
      ...overrides.media_cleanup,
    },
    model_runtime: { default_model: "gpt-4", ...overrides.model_runtime },
    model_preferences: overrides.model_preferences,
    model_label_definitions: overrides.model_label_definitions,
    model_label_group_definitions: overrides.model_label_group_definitions,
  },
});

describe("regionMapping", () => {
  it("maps the display region", () => {
    expect(toDisplaySettingRequest(buildEnvelope({ display: { timezone: "localtime" } }))).toEqual({
      timezone: "localtime",
    });
  });

  it("maps the chat region as whole nested submodels", () => {
    const request = toChatSettingRequest(buildEnvelope());
    expect(request).toEqual({
      title_generation: {
        auto_title_generation_enabled: true,
        title_generation_media_enabled: false,
        title_generation_model_enabled: false,
        title_generation_model_id: null,
        auto_title_generation_prompt: "prompt",
        auto_multiple_title_generation_prompt: "multi-prompt",
        auto_multiple_title_generation_max_tokens: 2000,
        title_generation_context_max_chars: 4500,
      },
      composer_text_draft_persistence_enabled: true,
      session_display: {
        session_open_scroll_position: "top",
        show_generation_time: true,
        keep_generation_time_after_completion: false,
        show_session_message_count: false,
        show_session_preview: false,
      },
      export: {
        chat_export_format: "json",
        chat_export_scope: "full_tree",
        chat_export_include_media: false,
      },
      reasoning_effort_default: "high",
      chat_model_view: USER_SETTING_DEFAULTS.settings.chat.chat_model_view,
      chat_parameter_view: USER_SETTING_DEFAULTS.settings.chat.chat_parameter_view,
      auto_save_workflow_execution_history_enabled:
        USER_SETTING_DEFAULTS.settings.chat.auto_save_workflow_execution_history_enabled,
    });
  });

  it("maps the attachments region", () => {
    expect(
      toAttachmentsSettingRequest(
        buildEnvelope({ attachments: { long_text_paste_auto_attach_threshold_bytes: trustedByteSize(4096) } }),
      ),
    ).toEqual({
      long_text_paste_auto_attach_threshold_bytes: trustedByteSize(4096),
      client_image_resize_enabled: true,
    });
  });

  it("drops envelope-only notification fields that the update type forbids", () => {
    const request = toNotificationsSettingRequest(buildEnvelope());
    expect(request.notification_settings).toEqual({
      show_success_toasts: true,
      show_info_toasts: false,
      record_success_history: true,
      record_info_history: false,
      workflow_notifications_enabled: true,
      save_error_context: false,
      history_max_items: 75,
    });
    expect(Object.keys(request.notification_settings ?? {})).not.toContain("created_at");
  });

  it("always sends a complete media_cleanup_policy since the field is required on the update type", () => {
    expect(
      toMediaCleanupSettingRequest(
        buildEnvelope({ media_cleanup: { media_cleanup_policy: { mode: "never", delayed_seconds: null } } }),
      ),
    ).toEqual({
      media_cleanup_policy: { mode: "never", delayed_seconds: null },
    });
  });

  it("maps the model runtime region", () => {
    expect(toModelRuntimeSettingRequest(buildEnvelope({ model_runtime: { default_model: "claude" } }))).toEqual({
      default_model: "claude",
    });
  });

  it("maps the model library region to an upsert request without delete or merge fields", () => {
    const envelope = buildEnvelope({
      model_preferences: { "model-a": { alias: "A", notes: "note", label_ids: ["label-1"], favorite: true } },
      model_label_definitions: { "label-1": { label_id: "label-1", name: "Label 1", group_id: "group-1" } },
      model_label_group_definitions: { "group-1": { group_id: "group-1", name: "Group 1", color: "#fff" } },
    });

    const request = toModelUserMetadataRequest(envelope);

    expect(request).toEqual({
      model_preferences: { "model-a": { alias: "A", notes: "note", label_ids: ["label-1"], favorite: true } },
      model_label_definitions: {
        "label-1": { name: "Label 1", group_id: "group-1", icon: undefined, description: undefined },
      },
      model_label_group_definitions: { "group-1": { name: "Group 1", color: "#fff" } },
    });
    expect(request.delete_model_preference_keys).toBeUndefined();
    expect(request.delete_model_label_ids).toBeUndefined();
    expect(request.delete_model_label_group_ids).toBeUndefined();
    expect(request.merge_model_labels).toBeUndefined();
  });

  it("omits model library fields entirely when the envelope has none", () => {
    const envelope = buildEnvelope();

    expect(toModelUserMetadataRequest(envelope)).toEqual({
      model_preferences: undefined,
      model_label_definitions: undefined,
      model_label_group_definitions: undefined,
    });
  });
});
