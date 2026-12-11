import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type {
  AttachmentsSettingsGroup,
  ChatSettingsGroup,
  DisplaySettingsGroup,
  MediaCleanupSettingsGroup,
  ModelRuntimeSettingsGroup,
  NotificationsSettingsGroup,
  UserSettingResponse,
} from "@/types/api/types.gen";
import { type ByteSize, parseByteSize } from "@/types/semantic-types.gen";

export type UserSettingGroups = {
  display: Required<DisplaySettingsGroup>;
  chat: Required<ChatSettingsGroup>;
  attachments: Required<AttachmentsSettingsGroup>;
  notifications: Required<NotificationsSettingsGroup>;
  media_cleanup: Required<MediaCleanupSettingsGroup>;
  model_runtime: Required<ModelRuntimeSettingsGroup>;
};

export type UserSetting = Omit<UserSettingResponse, "message_text_max_bytes" | "settings"> & {
  settings: UserSettingGroups;
  message_text_max_bytes: ByteSize;
};

export const DEFAULT_SETTING: UserSetting = {
  ...USER_SETTING_DEFAULTS,
  temporary_attachment_retention_hours: 1,
};

export const mapSettingResponse = (data: UserSettingResponse): UserSetting => ({
  ...DEFAULT_SETTING,
  ...data,
  settings: {
    display: { ...DEFAULT_SETTING.settings.display, ...data.settings?.display },
    chat: { ...DEFAULT_SETTING.settings.chat, ...data.settings?.chat },
    notifications: { ...DEFAULT_SETTING.settings.notifications, ...data.settings?.notifications },
    media_cleanup: { ...DEFAULT_SETTING.settings.media_cleanup, ...data.settings?.media_cleanup },
    model_runtime: { ...DEFAULT_SETTING.settings.model_runtime, ...data.settings?.model_runtime },
    attachments: {
      ...DEFAULT_SETTING.settings.attachments,
      ...data.settings?.attachments,
      long_text_paste_auto_attach_threshold_bytes:
        data.settings?.attachments?.long_text_paste_auto_attach_threshold_bytes === undefined
          ? DEFAULT_SETTING.settings.attachments.long_text_paste_auto_attach_threshold_bytes
          : data.settings.attachments.long_text_paste_auto_attach_threshold_bytes === null
            ? null
            : parseByteSize(data.settings.attachments.long_text_paste_auto_attach_threshold_bytes),
    },
  },
  message_text_max_bytes:
    data.message_text_max_bytes === undefined || data.message_text_max_bytes === null
      ? DEFAULT_SETTING.message_text_max_bytes
      : parseByteSize(data.message_text_max_bytes),
});
