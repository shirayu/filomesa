import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useSettingMutations } from "@/hooks/useSettingMutations";
import type {
  UpdateAttachmentsSettingsApiUsersMeSettingsAttachmentsPutResponse,
  UpdateChatSettingsApiUsersMeSettingsChatPutResponse,
  UpdateDisplaySettingsApiUsersMeSettingsDisplayPutResponse,
  UpdateMediaCleanupSettingsApiUsersMeSettingsMediaCleanupPutResponse,
  UpdateModelRuntimeSettingsApiUsersMeSettingsModelRuntimePutResponse,
  UpdateModelUserMetadataApiUsersMeModelsMetadataPutResponse,
  UpdateNotificationsSettingsApiUsersMeSettingsNotificationsPutResponse,
  UserSettingResponse,
} from "@/types/api/types.gen";

type AssertUserSettingResponse<T extends UserSettingResponse> = T;
type GeneratedSettingSnapshotMutationResponses = [
  AssertUserSettingResponse<UpdateDisplaySettingsApiUsersMeSettingsDisplayPutResponse>,
  AssertUserSettingResponse<UpdateChatSettingsApiUsersMeSettingsChatPutResponse>,
  AssertUserSettingResponse<UpdateAttachmentsSettingsApiUsersMeSettingsAttachmentsPutResponse>,
  AssertUserSettingResponse<UpdateMediaCleanupSettingsApiUsersMeSettingsMediaCleanupPutResponse>,
  AssertUserSettingResponse<UpdateNotificationsSettingsApiUsersMeSettingsNotificationsPutResponse>,
  AssertUserSettingResponse<UpdateModelRuntimeSettingsApiUsersMeSettingsModelRuntimePutResponse>,
  AssertUserSettingResponse<UpdateModelUserMetadataApiUsersMeModelsMetadataPutResponse>,
];

const generatedSettingSnapshotMutationKeys = [
  "updateAttachmentsSetting",
  "updateChatSetting",
  "updateDisplaySetting",
  "updateMediaCleanupSetting",
  "updateModelRuntimeSetting",
  "updateModelUserMetadata",
  "updateNotificationsSetting",
] as const;

type GeneratedSettingSnapshotMutationKey = (typeof generatedSettingSnapshotMutationKeys)[number];
const assertGeneratedSettingSnapshotMutationResponses = <T extends GeneratedSettingSnapshotMutationResponses>(
  _value: T,
): void => undefined;
void assertGeneratedSettingSnapshotMutationResponses;

const mocks = vi.hoisted(() => ({
  queryClient: { name: "query-client" },
  syncSetting: vi.fn(),
  publishCrossTabEvent: vi.fn(),
  recoverAuthThenRetry: vi.fn(),
  updateDisplaySetting: vi.fn(),
  updateMediaCleanupSetting: vi.fn(),
  updateChatSetting: vi.fn(),
  updateAttachmentsSetting: vi.fn(),
  updateNotificationsSetting: vi.fn(),
  updateModelRuntimeSetting: vi.fn(),
  updateModelUserMetadata: vi.fn(),
}));

vi.mock("@tanstack/react-query", () => ({
  useQueryClient: () => mocks.queryClient,
}));

vi.mock("@/hooks/api/authRecovery", () => ({
  recoverAuthThenRetry: (...args: unknown[]) => mocks.recoverAuthThenRetry(...args),
}));

vi.mock("@/hooks/useUserSetting", () => ({
  useUserSetting: () => ({ syncSetting: mocks.syncSetting }),
}));

vi.mock("@/lib/api-client", () => ({
  apiClient: { name: "api-client" },
}));

vi.mock("@/services/crossTabEventBus", () => ({
  crossTabEventService: {
    publish: (...args: unknown[]) => mocks.publishCrossTabEvent(...args),
  },
}));

vi.mock("@/types/api", () => ({
  updateDisplaySettingsApiUsersMeSettingsDisplayPut: (...args: unknown[]) => mocks.updateDisplaySetting(...args),
  updateMediaCleanupSettingsApiUsersMeSettingsMediaCleanupPut: (...args: unknown[]) =>
    mocks.updateMediaCleanupSetting(...args),
  updateChatSettingsApiUsersMeSettingsChatPut: (...args: unknown[]) => mocks.updateChatSetting(...args),
  updateAttachmentsSettingsApiUsersMeSettingsAttachmentsPut: (...args: unknown[]) =>
    mocks.updateAttachmentsSetting(...args),
  updateNotificationsSettingsApiUsersMeSettingsNotificationsPut: (...args: unknown[]) =>
    mocks.updateNotificationsSetting(...args),
  updateModelRuntimeSettingsApiUsersMeSettingsModelRuntimePut: (...args: unknown[]) =>
    mocks.updateModelRuntimeSetting(...args),
  updateModelUserMetadataApiUsersMeModelsMetadataPut: (...args: unknown[]) => mocks.updateModelUserMetadata(...args),
}));

describe("useSettingMutations", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mocks.recoverAuthThenRetry.mockImplementation(
      async (_authRecoveryService, _queryClient, request: () => Promise<unknown>) => request(),
    );
  });

  it("filters undefined fields before updating display settings and syncs returned data", async () => {
    const syncedSetting = { timezone: "UTC" };
    mocks.updateDisplaySetting.mockResolvedValue({ data: syncedSetting });

    const { result } = renderHook(() => useSettingMutations());

    await result.current.updateDisplaySetting({ timezone: "UTC" });

    expect(mocks.recoverAuthThenRetry).toHaveBeenCalledWith(
      expect.anything(),
      mocks.queryClient,
      expect.any(Function),
      { mode: "authenticated-only" },
    );
    expect(mocks.updateDisplaySetting).toHaveBeenCalledWith({
      client: { name: "api-client" },
      body: { timezone: "UTC" },
    });
    expect(mocks.syncSetting).toHaveBeenCalledWith(syncedSetting);
    expect(mocks.publishCrossTabEvent).toHaveBeenCalledWith({
      type: "settings.changed",
      payload: {},
    });
  });

  it("does not sync or publish settings when the endpoint returns no data", async () => {
    mocks.updateChatSetting.mockResolvedValue({});

    const { result } = renderHook(() => useSettingMutations());

    await result.current.updateChatSetting({ session_display: { show_generation_time: false } });

    expect(mocks.updateChatSetting).toHaveBeenCalledWith({
      client: { name: "api-client" },
      body: { session_display: { show_generation_time: false } },
    });
    expect(mocks.syncSetting).not.toHaveBeenCalled();
    expect(mocks.publishCrossTabEvent).not.toHaveBeenCalled();
  });

  it("connects every generated setting snapshot mutation to sync and publish", async () => {
    const savedSetting = { timezone: "UTC" };
    mocks.updateAttachmentsSetting.mockResolvedValue({ data: savedSetting });
    mocks.updateNotificationsSetting.mockResolvedValue({ data: savedSetting });
    mocks.updateModelRuntimeSetting.mockResolvedValue({ data: savedSetting });
    mocks.updateDisplaySetting.mockResolvedValue({ data: savedSetting });
    mocks.updateChatSetting.mockResolvedValue({ data: savedSetting });
    mocks.updateMediaCleanupSetting.mockResolvedValue({ data: savedSetting });
    mocks.updateModelUserMetadata.mockResolvedValue({ data: savedSetting });

    const { result } = renderHook(() => useSettingMutations());

    expect(Object.keys(result.current).sort()).toEqual([...generatedSettingSnapshotMutationKeys]);

    void (result.current satisfies Record<GeneratedSettingSnapshotMutationKey, unknown>);

    await result.current.updateDisplaySetting({ timezone: "UTC" });
    await result.current.updateChatSetting({ session_display: { show_generation_time: false } });
    await result.current.updateMediaCleanupSetting({
      media_cleanup_policy: { mode: "immediate", delayed_seconds: null },
    });
    await result.current.updateAttachmentsSetting({ client_image_resize_enabled: true });
    await result.current.updateNotificationsSetting({ notification_settings: { show_success_toasts: true } });
    await result.current.updateModelRuntimeSetting({ default_model: "gpt-4" });
    await result.current.updateModelUserMetadata({ model_preferences: { "model-a": { pinned: true } } });

    expect(mocks.syncSetting).toHaveBeenCalledTimes(generatedSettingSnapshotMutationKeys.length);
    expect(mocks.publishCrossTabEvent).toHaveBeenCalledTimes(generatedSettingSnapshotMutationKeys.length);
    expect(mocks.publishCrossTabEvent).toHaveBeenCalledWith({
      type: "settings.changed",
      payload: {},
    });

    expect(mocks.updateAttachmentsSetting).toHaveBeenCalledWith({
      client: { name: "api-client" },
      body: { client_image_resize_enabled: true },
    });
    expect(mocks.updateNotificationsSetting).toHaveBeenCalledWith({
      client: { name: "api-client" },
      body: { notification_settings: { show_success_toasts: true } },
    });
    expect(mocks.updateModelRuntimeSetting).toHaveBeenCalledWith({
      client: { name: "api-client" },
      body: { default_model: "gpt-4" },
    });
    expect(mocks.updateModelUserMetadata).toHaveBeenCalledWith({
      client: { name: "api-client" },
      body: { model_preferences: { "model-a": { pinned: true } } },
    });
  });
});
