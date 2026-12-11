import { describe, expect, it } from "vitest";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type { UserSettingExportResponse } from "@/types/api/types.gen";
import { trustedByteSize } from "@/types/semantic-types.gen";
import { parseSettingExportEnvelope, SETTING_IMPORT_ERROR_CODE, SettingImportError } from "./userSettingEnvelope";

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

describe("parseSettingExportEnvelope", () => {
  it("parses a valid export envelope", () => {
    const parsed = parseSettingExportEnvelope(JSON.stringify(validEnvelope));
    expect(parsed.settings.display.timezone).toBe("UTC");
    expect(parsed.settings.notifications.notification_settings).toEqual(
      USER_SETTING_DEFAULTS.settings.notifications.notification_settings,
    );
  });

  it("defaults a missing title context limit in an older export", () => {
    const { title_generation_context_max_chars: _contextLimit, ...legacyTitleGeneration } =
      validEnvelope.settings.chat.title_generation!;
    const legacyEnvelope = {
      ...validEnvelope,
      settings: {
        ...validEnvelope.settings,
        chat: {
          ...validEnvelope.settings.chat,
          title_generation: legacyTitleGeneration,
        },
      },
    };

    const parsed = parseSettingExportEnvelope(JSON.stringify(legacyEnvelope));

    expect(parsed.settings.chat.title_generation).toMatchObject({ title_generation_context_max_chars: 3000 });
  });

  it("rejects invalid JSON", () => {
    expect.assertions(2);
    try {
      parseSettingExportEnvelope("{not json");
    } catch (error) {
      expect(error).toBeInstanceOf(SettingImportError);
      if (error instanceof SettingImportError) {
        expect(error.code).toBe(SETTING_IMPORT_ERROR_CODE.INVALID_JSON);
      }
    }
  });

  it("rejects a schema_version mismatch", () => {
    expect.assertions(2);
    try {
      parseSettingExportEnvelope(JSON.stringify({ ...validEnvelope, schema_version: 999 }));
    } catch (error) {
      expect(error).toBeInstanceOf(SettingImportError);
      if (error instanceof SettingImportError) {
        expect(error.code).toBe(SETTING_IMPORT_ERROR_CODE.SCHEMA_VERSION_MISMATCH);
      }
    }
  });

  it("rejects schema_version 1 (retired flat format)", () => {
    expect.assertions(2);
    try {
      parseSettingExportEnvelope(JSON.stringify({ ...validEnvelope, schema_version: 1 }));
    } catch (error) {
      expect(error).toBeInstanceOf(SettingImportError);
      if (error instanceof SettingImportError) {
        expect(error.code).toBe(SETTING_IMPORT_ERROR_CODE.SCHEMA_VERSION_MISMATCH);
      }
    }
  });

  it("rejects an export envelope without schema_version as a version mismatch", () => {
    expect.assertions(2);
    try {
      const { schema_version: _schemaVersion, ...unversionedEnvelope } = validEnvelope;
      parseSettingExportEnvelope(JSON.stringify(unversionedEnvelope));
    } catch (error) {
      expect(error).toBeInstanceOf(SettingImportError);
      if (error instanceof SettingImportError) {
        expect(error.code).toBe(SETTING_IMPORT_ERROR_CODE.SCHEMA_VERSION_MISMATCH);
      }
    }
  });

  it("rejects an unknown top-level key", () => {
    expect.assertions(2);
    try {
      parseSettingExportEnvelope(JSON.stringify({ ...validEnvelope, unexpected_field: true }));
    } catch (error) {
      expect(error).toBeInstanceOf(SettingImportError);
      if (error instanceof SettingImportError) {
        expect(error.code).toBe(SETTING_IMPORT_ERROR_CODE.INVALID_SHAPE);
      }
    }
  });

  it("rejects a type mismatch on a known field", () => {
    expect.assertions(2);
    try {
      parseSettingExportEnvelope(
        JSON.stringify({
          ...validEnvelope,
          settings: {
            ...validEnvelope.settings,
            chat: {
              ...validEnvelope.settings.chat,
              title_generation: {
                ...validEnvelope.settings.chat.title_generation,
                auto_title_generation_enabled: "yes",
              },
            },
          },
        }),
      );
    } catch (error) {
      expect(error).toBeInstanceOf(SettingImportError);
      if (error instanceof SettingImportError) {
        expect(error.code).toBe(SETTING_IMPORT_ERROR_CODE.INVALID_SHAPE);
      }
    }
  });
});
