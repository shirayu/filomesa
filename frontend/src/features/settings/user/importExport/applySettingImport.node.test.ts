import { describe, expect, it, vi } from "vitest";
import type { useSettingMutations } from "@/hooks/useSettingMutations";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type { UserSettingExportResponse } from "@/types/api/types.gen";
import { trustedByteSize } from "@/types/semantic-types.gen";
import { applySettingImport } from "./applySettingImport";
import { SETTING_IMPORT_REGIONS } from "./regionMapping";

const buildEnvelope = (): UserSettingExportResponse => ({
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
    model_preferences: { "model-a": { alias: "A", notes: "note", label_ids: ["label-1"], favorite: true } },
    model_label_definitions: { "label-1": { label_id: "label-1", name: "Label 1", group_id: "group-1" } },
    model_label_group_definitions: { "group-1": { group_id: "group-1", name: "Group 1", color: "#fff" } },
  },
});

const buildMutations = (): ReturnType<typeof useSettingMutations> => ({
  updateDisplaySetting: vi.fn().mockResolvedValue(undefined),
  updateChatSetting: vi.fn().mockResolvedValue(undefined),
  updateAttachmentsSetting: vi.fn().mockResolvedValue(undefined),
  updateNotificationsSetting: vi.fn().mockResolvedValue(undefined),
  updateMediaCleanupSetting: vi.fn().mockResolvedValue(undefined),
  updateModelRuntimeSetting: vi.fn().mockResolvedValue(undefined),
  updateModelUserMetadata: vi.fn().mockResolvedValue(undefined),
});

describe("applySettingImport", () => {
  it("applies every region in order and reports success", async () => {
    const mutations = buildMutations();
    const summary = await applySettingImport(buildEnvelope(), mutations);

    expect(summary.succeededRegions).toEqual([...SETTING_IMPORT_REGIONS]);
    expect(summary.failedRegions).toEqual([]);
    expect(mutations.updateChatSetting).toHaveBeenCalledWith(
      expect.objectContaining({
        title_generation: expect.objectContaining({ title_generation_context_max_chars: 4500 }),
      }),
    );
    expect(mutations.updateModelUserMetadata).toHaveBeenCalledWith({
      model_preferences: { "model-a": { alias: "A", notes: "note", label_ids: ["label-1"], favorite: true } },
      model_label_definitions: {
        "label-1": { name: "Label 1", group_id: "group-1", icon: undefined, description: undefined },
      },
      model_label_group_definitions: { "group-1": { name: "Group 1", color: "#fff" } },
    });

    const callOrder = [
      mutations.updateDisplaySetting,
      mutations.updateChatSetting,
      mutations.updateAttachmentsSetting,
      mutations.updateNotificationsSetting,
      mutations.updateMediaCleanupSetting,
      mutations.updateModelRuntimeSetting,
      mutations.updateModelUserMetadata,
    ].map((fn) => vi.mocked(fn).mock.invocationCallOrder[0]);
    expect(callOrder).toEqual([...callOrder].sort((a, b) => a - b));
  });

  it("continues past a region failure and still applies the remaining regions", async () => {
    const mutations = buildMutations();
    const failure = new Error("attachments region rejected");
    vi.mocked(mutations.updateAttachmentsSetting).mockRejectedValue(failure);

    const summary = await applySettingImport(buildEnvelope(), mutations);

    expect(summary.succeededRegions).toEqual([
      "display",
      "chat",
      "notifications",
      "mediaCleanup",
      "modelRuntime",
      "modelLibrary",
    ]);
    expect(summary.failedRegions).toEqual(["attachments"]);
    expect(mutations.updateNotificationsSetting).toHaveBeenCalledOnce();
    expect(mutations.updateMediaCleanupSetting).toHaveBeenCalledOnce();
    expect(mutations.updateModelRuntimeSetting).toHaveBeenCalledOnce();

    const failureResult = summary.results.find((result) => result.region === "attachments");
    expect(failureResult).toMatchObject({ region: "attachments", status: "failure", error: failure });
  });

  it("sends a complete media_cleanup_policy value in the mediaCleanup region call", async () => {
    const mutations = buildMutations();
    const envelope = buildEnvelope();

    await applySettingImport(envelope, mutations);

    expect(mutations.updateMediaCleanupSetting).toHaveBeenCalledWith({
      media_cleanup_policy: envelope.settings.media_cleanup.media_cleanup_policy,
    });
  });
});
