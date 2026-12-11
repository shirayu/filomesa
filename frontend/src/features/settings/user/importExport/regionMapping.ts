import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type {
  ModelLabelDefinition,
  ModelLabelDefinitionUpdate,
  ModelLabelGroupDefinition,
  ModelLabelGroupDefinitionUpdate,
  ModelSetting,
  ModelSettingUpdate,
  UpdateAttachmentsSettingRequest,
  UpdateChatSettingRequest,
  UpdateDisplaySettingRequest,
  UpdateMediaCleanupSettingRequest,
  UpdateModelRuntimeSettingRequest,
  UpdateModelUserMetadataRequest,
  UpdateNotificationsSettingRequest,
  UserSettingExportResponse,
} from "@/types/api/types.gen";

export const SETTING_IMPORT_REGIONS = [
  "display",
  "chat",
  "attachments",
  "notifications",
  "mediaCleanup",
  "modelRuntime",
  "modelLibrary",
] as const;

export type SettingImportRegion = (typeof SETTING_IMPORT_REGIONS)[number];

export const toDisplaySettingRequest = (envelope: UserSettingExportResponse): UpdateDisplaySettingRequest => ({
  timezone: envelope.settings.display.timezone,
});

export const toChatSettingRequest = (envelope: UserSettingExportResponse): UpdateChatSettingRequest => {
  const chat = envelope.settings.chat;
  return {
    title_generation: chat.title_generation,
    session_display: chat.session_display,
    export: chat.export,
    composer_text_draft_persistence_enabled: chat.composer_text_draft_persistence_enabled,
    reasoning_effort_default: chat.reasoning_effort_default,
    chat_model_view: chat.chat_model_view,
    chat_parameter_view: chat.chat_parameter_view,
    auto_save_workflow_execution_history_enabled: chat.auto_save_workflow_execution_history_enabled,
  };
};

export const toAttachmentsSettingRequest = (envelope: UserSettingExportResponse): UpdateAttachmentsSettingRequest => ({
  long_text_paste_auto_attach_threshold_bytes:
    envelope.settings.attachments.long_text_paste_auto_attach_threshold_bytes,
  client_image_resize_enabled: envelope.settings.attachments.client_image_resize_enabled,
});

/**
 * `NotificationSettings` (envelope) is a read-model value type; `NotificationSettingsUpdate`
 * (PUT body) is a distinct `extra="forbid"` partial-update type. Only fields defined on the
 * update type may be forwarded.
 */
export const toNotificationsSettingRequest = (
  envelope: UserSettingExportResponse,
): UpdateNotificationsSettingRequest => {
  const notificationSettings =
    envelope.settings.notifications.notification_settings ??
    USER_SETTING_DEFAULTS.settings.notifications.notification_settings;
  return {
    notification_settings: {
      show_success_toasts: notificationSettings.show_success_toasts,
      show_info_toasts: notificationSettings.show_info_toasts,
      record_success_history: notificationSettings.record_success_history,
      record_info_history: notificationSettings.record_info_history,
      workflow_notifications_enabled: notificationSettings.workflow_notifications_enabled,
      save_error_context: notificationSettings.save_error_context,
      history_max_items: notificationSettings.history_max_items,
    },
  };
};

export const toMediaCleanupSettingRequest = (
  envelope: UserSettingExportResponse,
): UpdateMediaCleanupSettingRequest => ({
  media_cleanup_policy:
    envelope.settings.media_cleanup.media_cleanup_policy ??
    USER_SETTING_DEFAULTS.settings.media_cleanup.media_cleanup_policy,
});

export const toModelRuntimeSettingRequest = (
  envelope: UserSettingExportResponse,
): UpdateModelRuntimeSettingRequest => ({
  default_model: envelope.settings.model_runtime.default_model,
});

/**
 * Model Library import is an upsert-merge: only keys present in the envelope are sent, and the
 * delete/merge fields are always omitted (left `undefined`) so that `PUT /users/me/models/metadata`
 * never removes labels, groups, or preferences the export snapshot did not know about.
 */
const isModelSetting = (value: unknown): value is ModelSetting => value !== null && typeof value === "object";

const isModelLabelDefinition = (value: unknown): value is ModelLabelDefinition =>
  value !== null && typeof value === "object" && "label_id" in value && "name" in value;

const isModelLabelGroupDefinition = (value: unknown): value is ModelLabelGroupDefinition =>
  value !== null && typeof value === "object" && "group_id" in value && "name" in value;

const toModelSettingUpdate = (setting: ModelSetting): ModelSettingUpdate => ({
  alias: setting.alias,
  notes: setting.notes,
  label_ids: setting.label_ids,
  favorite: setting.favorite,
});

const toModelLabelDefinitionUpdate = (definition: ModelLabelDefinition): ModelLabelDefinitionUpdate => ({
  name: definition.name,
  group_id: definition.group_id,
  icon: definition.icon,
  description: definition.description,
});

const toModelLabelGroupDefinitionUpdate = (definition: ModelLabelGroupDefinition): ModelLabelGroupDefinitionUpdate => ({
  name: definition.name,
  color: definition.color,
});

export const toModelUserMetadataRequest = (envelope: UserSettingExportResponse): UpdateModelUserMetadataRequest => {
  const modelPreferences = envelope.settings.model_preferences;
  const modelLabelDefinitions = envelope.settings.model_label_definitions;
  const modelLabelGroupDefinitions = envelope.settings.model_label_group_definitions;

  return {
    model_preferences: modelPreferences
      ? Object.fromEntries(
          Object.entries(modelPreferences)
            .filter((entry): entry is [string, ModelSetting] => isModelSetting(entry[1]))
            .map(([modelId, setting]) => [modelId, toModelSettingUpdate(setting)]),
        )
      : undefined,
    model_label_definitions: modelLabelDefinitions
      ? Object.fromEntries(
          Object.entries(modelLabelDefinitions)
            .filter((entry): entry is [string, ModelLabelDefinition] => isModelLabelDefinition(entry[1]))
            .map(([labelId, definition]) => [labelId, toModelLabelDefinitionUpdate(definition)]),
        )
      : undefined,
    model_label_group_definitions: modelLabelGroupDefinitions
      ? Object.fromEntries(
          Object.entries(modelLabelGroupDefinitions)
            .filter((entry): entry is [string, ModelLabelGroupDefinition] => isModelLabelGroupDefinition(entry[1]))
            .map(([groupId, definition]) => [groupId, toModelLabelGroupDefinitionUpdate(definition)]),
        )
      : undefined,
  };
};
