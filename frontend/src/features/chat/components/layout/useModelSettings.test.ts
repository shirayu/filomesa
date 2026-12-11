import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE } from "@/utils/modelSelectorView";
import { useModelSettings } from "./useModelSettings";

const mockUserSetting = vi.hoisted(() => ({
  setting: {
    model_label_definitions: {},
    settings: {
      chat: {
        chat_model_view: {
          grouping_mode: "provider",
          pin_favorite_models_first: false,
          filter_sort_state: {
            version: 7,
            capability_filter: "all",
            running_filter: "all",
            min_bytes: 0,
            max_bytes: 64 * 1024 ** 3,
            include_unknown_size: true,
            favorite_filter: "all",
            provider_id: null,
            label_filter_mode: "all",
            label_id: null,
            sort_mode: "default",
          },
        },
      },
    },
  },
}));

const mockEnqueueChatModelViewPatch = vi.hoisted(() => vi.fn());
const mockUpdateChatSetting = vi.hoisted(() => vi.fn());

vi.mock("@/hooks/useUserSetting", () => ({
  useUserSetting: () => ({
    setting: mockUserSetting.setting,
    isLoading: false,
  }),
  useOptionalUserSetting: () => ({
    setting: mockUserSetting.setting,
    enqueueChatModelViewPatch: mockEnqueueChatModelViewPatch,
    isLoading: false,
  }),
}));

vi.mock("@/hooks/useSettingMutations", () => ({
  useSettingMutations: () => ({ updateChatSetting: mockUpdateChatSetting }),
}));

vi.mock("@/features/notifications/NotificationProvider", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/features/notifications/NotificationProvider")>()),
  useNotificationActions: () => ({ reportOperationFailure: vi.fn() }),
}));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  normalizeError: (error: unknown) => error,
  useApiErrorHandler: () => ({ notifyError: vi.fn() }),
}));

describe("useModelSettings", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.useFakeTimers();
    mockUpdateChatSetting.mockResolvedValue({ chat_model_view: mockUserSetting.setting.settings.chat.chat_model_view });
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("uses the server chat model view from user settings", () => {
    const { result } = renderHook(() => useModelSettings((key) => key));

    expect(result.current.effectiveSettings).toMatchObject({
      groupingMode: "provider",
      pinFavoriteModelsFirst: false,
    });
  });

  it("uses default filter state from the server snapshot", () => {
    const { result } = renderHook(() => useModelSettings((key) => key));

    expect(result.current.currentFilterSortState).toEqual(DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE);
  });

  it("delegates setting patches to the provider-owned persistence queue", () => {
    const { result } = renderHook(() => useModelSettings((key) => key));
    act(() => result.current.setStoredGroupingMode("family"));
    expect(mockEnqueueChatModelViewPatch).toHaveBeenCalledWith(
      { groupingMode: "family" },
      expect.any(Function),
      expect.any(Function),
    );
  });

  it("delegates later changes as independent patches", () => {
    const { result } = renderHook(() => useModelSettings((key) => key));

    act(() => result.current.setStoredGroupingMode("family"));
    act(() => result.current.setRunningFilter("running"));
    expect(mockEnqueueChatModelViewPatch).toHaveBeenNthCalledWith(
      1,
      { groupingMode: "family" },
      expect.any(Function),
      expect.any(Function),
    );
    expect(mockEnqueueChatModelViewPatch).toHaveBeenNthCalledWith(
      2,
      { filterSortState: { runningFilter: "running" } },
      expect.any(Function),
      expect.any(Function),
    );
  });
});
