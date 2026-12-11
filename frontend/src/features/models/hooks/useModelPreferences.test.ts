import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useModelPreferences } from "@/hooks/useModelPreferences";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type { ModelSetting } from "@/types/api/types.gen";
import { trustedByteSize, trustedModelAnnotationKey } from "@/types/semantic-types.gen";

const mockUpdatePreference = vi.fn();

// Mock the useUserSetting hook
vi.mock("@/hooks/useUserSetting", () => ({
  useUserSetting: vi.fn(),
}));

vi.mock("@/hooks/useSettingMutations", () => ({
  useSettingMutations: () => ({
    updateModelUserMetadata: mockUpdatePreference,
  }),
}));

import { useUserSetting } from "@/hooks/useUserSetting";

type TestUserPreference = ReturnType<typeof useUserSetting>["setting"];

const defaultPreference: TestUserPreference = {
  settings: {
    display: { timezone: "localtime" },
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
};

const createPreference = (overrides: Partial<TestUserPreference> = {}): TestUserPreference => ({
  ...defaultPreference,
  ...overrides,
  settings: {
    ...defaultPreference.settings,
    ...overrides.settings,
    chat: { ...defaultPreference.settings.chat, ...overrides.settings?.chat },
    attachments: { ...defaultPreference.settings.attachments, ...overrides.settings?.attachments },
    notifications: { ...defaultPreference.settings.notifications, ...overrides.settings?.notifications },
  },
});

describe("useModelPreferences", () => {
  const GPT4_KEY = trustedModelAnnotationKey("mk1:gpt-4:aaaaaaaa");
  const GPT35_KEY = trustedModelAnnotationKey("mk1:gpt-3.5-turbo:bbbbbbbb");
  const NEW_MODEL_KEY = trustedModelAnnotationKey("mk1:new-model:cccccccc");
  const MISSING_MODEL_KEY = trustedModelAnnotationKey("mk1:missing-model:dddddddd");
  const SPECIAL_MODEL_KEY = trustedModelAnnotationKey("mk1:model-with-special-chars-123:eeeeeeee");
  const mockModelPreferences: Record<string, ModelSetting> = {
    [GPT4_KEY]: { notes: "Production model", favorite: true },
    [GPT35_KEY]: { notes: "Development model", favorite: false },
  };
  const buildContextValue = (overrides: Partial<TestUserPreference> = {}): ReturnType<typeof useUserSetting> => ({
    setting: createPreference(overrides),
    syncSetting: vi.fn(),
    reloadSetting: vi.fn(),
    enqueueChatModelViewPatch: vi.fn(),
    isLoading: false,
  });

  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(useUserSetting).mockReturnValue(buildContextValue({ model_preferences: mockModelPreferences }));
  });

  describe("modelPreferences", () => {
    it("should return empty object when no model preferences exist", () => {
      vi.mocked(useUserSetting).mockReturnValue(buildContextValue({ model_preferences: null }));

      const { result } = renderHook(() => useModelPreferences());

      expect(result.current.modelPreferences).toEqual({});
    });

    it("should return model preferences from user preference", () => {
      const { result } = renderHook(() => useModelPreferences());

      expect(result.current.modelPreferences).toEqual(mockModelPreferences);
    });

    it("should memoize model preferences", () => {
      const { result, rerender } = renderHook(() => useModelPreferences());

      const firstResult = result.current.modelPreferences;
      rerender();
      const secondResult = result.current.modelPreferences;

      expect(firstResult).toBe(secondResult);
    });
  });

  describe("getModelPreference", () => {
    it("should return model preference for existing model", () => {
      const { result } = renderHook(() => useModelPreferences());

      const preference = result.current.getModelPreference(GPT4_KEY);

      expect(preference).toEqual({ notes: "Production model", favorite: true });
    });

    it("should return null for non-existent model", () => {
      const { result } = renderHook(() => useModelPreferences());

      const preference = result.current.getModelPreference(MISSING_MODEL_KEY);

      expect(preference).toBeNull();
    });

    it("should handle empty model preferences", () => {
      vi.mocked(useUserSetting).mockReturnValue(buildContextValue({ model_preferences: null }));

      const { result } = renderHook(() => useModelPreferences());

      const preference = result.current.getModelPreference(GPT4_KEY);

      expect(preference).toBeNull();
    });
  });

  describe("updateModelPreference", () => {
    it("should update model preference for existing model", async () => {
      const { result } = renderHook(() => useModelPreferences());

      const newPreference: ModelSetting = { notes: "Updated memo", favorite: true };

      await act(async () => {
        await result.current.updateModelPreference(GPT4_KEY, newPreference);
      });

      await waitFor(() => {
        expect(mockUpdatePreference).toHaveBeenCalledWith({
          model_preferences: {
            ...mockModelPreferences,
            [GPT4_KEY]: newPreference,
          },
        });
      });
    });

    it("should add new model preference for non-existent model", async () => {
      const { result } = renderHook(() => useModelPreferences());

      const newPreference: ModelSetting = { notes: "New model", favorite: true };

      await act(async () => {
        await result.current.updateModelPreference(NEW_MODEL_KEY, newPreference);
      });

      await waitFor(() => {
        expect(mockUpdatePreference).toHaveBeenCalledWith({
          model_preferences: {
            ...mockModelPreferences,
            [NEW_MODEL_KEY]: newPreference,
          },
        });
      });
    });

    it("should handle empty notes and favorite fields", async () => {
      const { result } = renderHook(() => useModelPreferences());

      const emptyPreference: ModelSetting = {};

      await act(async () => {
        await result.current.updateModelPreference(GPT4_KEY, emptyPreference);
      });

      await waitFor(() => {
        expect(mockUpdatePreference).toHaveBeenCalledWith({
          model_preferences: {
            ...mockModelPreferences,
            [GPT4_KEY]: emptyPreference,
          },
        });
      });
    });

    it("should preserve other model preferences when updating", async () => {
      const { result } = renderHook(() => useModelPreferences());

      const newPreference: ModelSetting = { notes: "Updated", favorite: true };

      await act(async () => {
        await result.current.updateModelPreference(GPT4_KEY, newPreference);
      });

      await waitFor(() => {
        const callArg = mockUpdatePreference.mock.calls[0][0];
        expect(callArg.model_preferences).toHaveProperty(GPT35_KEY);
        expect(callArg.model_preferences[GPT35_KEY]).toEqual(mockModelPreferences[GPT35_KEY]);
      });
    });

    it("should handle update errors gracefully", async () => {
      const error = new Error("Update failed");
      mockUpdatePreference.mockRejectedValueOnce(error);

      const { result } = renderHook(() => useModelPreferences());

      await expect(
        act(async () => {
          await result.current.updateModelPreference(GPT4_KEY, { notes: "test", favorite: true });
        }),
      ).rejects.toThrow("Update failed");
    });
  });

  describe("edge cases", () => {
    it("should handle undefined model_preferences", () => {
      vi.mocked(useUserSetting).mockReturnValue(buildContextValue({ model_preferences: undefined }));

      const { result } = renderHook(() => useModelPreferences());

      expect(result.current.modelPreferences).toEqual({});
      expect(result.current.getModelPreference(MISSING_MODEL_KEY)).toBeNull();
    });

    it("should handle special characters in model IDs", async () => {
      const { result } = renderHook(() => useModelPreferences());

      const preference: ModelSetting = { notes: "Special model", favorite: true };

      await act(async () => {
        await result.current.updateModelPreference(SPECIAL_MODEL_KEY, preference);
      });

      await waitFor(() => {
        expect(mockUpdatePreference).toHaveBeenCalledWith({
          model_preferences: {
            ...mockModelPreferences,
            [SPECIAL_MODEL_KEY]: preference,
          },
        });
      });
    });
  });
});
