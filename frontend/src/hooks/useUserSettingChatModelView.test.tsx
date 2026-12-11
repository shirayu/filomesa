import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, renderHook, waitFor } from "@testing-library/react";
import { type ReactNode, useEffect, useState } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { useSettingMutations } from "@/hooks/useSettingMutations";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type { UserSettingResponse } from "@/types/api/types.gen";
import { UserSettingProvider, useUserSetting } from "./useUserSetting";

const mocks = vi.hoisted(() => ({
  getSettings: vi.fn(),
  updateChatSetting: vi.fn(),
  notify: vi.fn(),
  subscribeCrossTabEvent: vi.fn(),
}));

vi.mock("@/hooks/useUserSetting", async () => {
  const actual = await vi.importActual<typeof import("./useUserSetting")>("./useUserSetting");
  return actual;
});

vi.mock("@/types/api", () => ({
  getUserSettingsApiUsersMeSettingsGet: (...args: unknown[]) => mocks.getSettings(...args),
  updateChatSettingsApiUsersMeSettingsChatPut: (...args: unknown[]) => mocks.updateChatSetting(...args),
}));

vi.mock("@/features/notifications/NotificationProvider", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/features/notifications/NotificationProvider")>();
  return {
    ...actual,
    useNotificationActions: () => ({ notify: (...args: Parameters<typeof mocks.notify>) => mocks.notify(...args) }),
  };
});

vi.mock("@/hooks/useNotifications", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/hooks/useNotifications")>();
  return {
    ...actual,
    useNotificationActions: () => ({ notify: (...args: Parameters<typeof mocks.notify>) => mocks.notify(...args) }),
  };
});

vi.mock("@/lib/api-client", () => ({ apiClient: {} }));
vi.mock("@/services/crossTabEventBus", () => ({
  crossTabEventService: { subscribe: vi.fn(() => vi.fn()) },
}));

const createDeferred = <T,>() => {
  let resolve: (value: T) => void = () => undefined;
  let reject: (reason?: unknown) => void = () => undefined;
  const promise = new Promise<T>((resolvePromise, rejectPromise) => {
    resolve = resolvePromise;
    reject = rejectPromise;
  });
  return { promise, resolve, reject };
};

const QueueConsumer = ({
  onReady,
}: {
  onReady: (enqueue: ReturnType<typeof useUserSetting>["enqueueChatModelViewPatch"]) => void;
}) => {
  const { enqueueChatModelViewPatch } = useUserSetting();
  useEffect(() => onReady(enqueueChatModelViewPatch), [enqueueChatModelViewPatch, onReady]);
  return null;
};

const remoteSetting = (): UserSettingResponse => ({
  ...USER_SETTING_DEFAULTS,
  temporary_attachment_retention_hours: 1,
  settings: {
    ...USER_SETTING_DEFAULTS.settings,
    chat: {
      ...USER_SETTING_DEFAULTS.settings.chat,
      chat_model_view: { ...USER_SETTING_DEFAULTS.settings.chat.chat_model_view, grouping_mode: "provider" },
    },
  },
});

const settingWithGrouping = (grouping_mode: "provider" | "family"): UserSettingResponse => ({
  ...USER_SETTING_DEFAULTS,
  temporary_attachment_retention_hours: 1,
  settings: {
    ...USER_SETTING_DEFAULTS.settings,
    chat: {
      ...USER_SETTING_DEFAULTS.settings.chat,
      chat_model_view: { ...USER_SETTING_DEFAULTS.settings.chat.chat_model_view, grouping_mode },
    },
  },
});

const wrapper = ({ children }: { children: ReactNode }) => {
  const [queryClient] = useState(() => new QueryClient({ defaultOptions: { queries: { retry: false } } }));
  return (
    <QueryClientProvider client={queryClient}>
      <UserSettingProvider>{children}</UserSettingProvider>
    </QueryClientProvider>
  );
};

describe("UserSettingProvider chat model view queue", () => {
  beforeEach(() => {
    mocks.getSettings.mockReset();
    mocks.updateChatSetting.mockReset();
    mocks.notify.mockReset();
  });

  it("keeps one save queue across selector consumer remounts", async () => {
    mocks.getSettings.mockResolvedValue({ data: { timezone: "UTC", model_preferences: null } });
    const firstSave = createDeferred<UserSettingResponse>();
    const secondSave = createDeferred<UserSettingResponse>();
    const save = vi
      .fn()
      .mockImplementationOnce(() => firstSave.promise)
      .mockImplementationOnce(() => secondSave.promise);
    const onError = vi.fn();
    let enqueue: ReturnType<typeof useUserSetting>["enqueueChatModelViewPatch"] | undefined;
    const onReady = (next: typeof enqueue) => {
      enqueue = next;
    };
    const queryClientForQueueTest = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const rendered = render(
      <QueryClientProvider client={queryClientForQueueTest}>
        <UserSettingProvider>
          <QueueConsumer key="first" onReady={onReady} />
        </UserSettingProvider>
      </QueryClientProvider>,
    );
    await waitFor(() => expect(mocks.getSettings).toHaveBeenCalledTimes(1));

    vi.useFakeTimers();
    try {
      act(() => enqueue?.({ groupingMode: "family" }, save, onError));
      await act(async () => vi.advanceTimersByTimeAsync(250));
      rendered.rerender(
        <QueryClientProvider client={queryClientForQueueTest}>
          <UserSettingProvider>
            <QueueConsumer key="second" onReady={onReady} />
          </UserSettingProvider>
        </QueryClientProvider>,
      );
      act(() => enqueue?.({ filterSortState: { runningFilter: "running" } }, save, onError));
      await act(async () => vi.advanceTimersByTimeAsync(250));

      expect(save).toHaveBeenCalledTimes(1);
      firstSave.resolve({
        ...USER_SETTING_DEFAULTS,
        temporary_attachment_retention_hours: 1,
        settings: {
          ...USER_SETTING_DEFAULTS.settings,
          chat: {
            ...USER_SETTING_DEFAULTS.settings.chat,
            chat_model_view: { ...USER_SETTING_DEFAULTS.settings.chat.chat_model_view, grouping_mode: "family" },
          },
        },
      });
      await act(async () => {
        await Promise.resolve();
        await Promise.resolve();
      });
      expect(save).toHaveBeenCalledTimes(2);
      expect(save.mock.calls[1][0].chat_model_view).toMatchObject({
        grouping_mode: "family",
        filter_sort_state: expect.objectContaining({ running_filter: "running" }),
      });
      secondSave.resolve({ ...USER_SETTING_DEFAULTS, temporary_attachment_retention_hours: 1 });
      await act(async () => {
        await Promise.resolve();
        await Promise.resolve();
      });
      expect(onError).not.toHaveBeenCalled();
    } finally {
      vi.useRealTimers();
      rendered.unmount();
    }
  });

  it("reuses the saved settings snapshot after the provider remounts", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const sessionWrapper = ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={queryClient}>
        <UserSettingProvider>{children}</UserSettingProvider>
      </QueryClientProvider>
    );
    const previousSetting = settingWithGrouping("provider");
    const savedSetting = settingWithGrouping("family");
    mocks.getSettings.mockResolvedValueOnce({ data: previousSetting }).mockResolvedValue({ data: savedSetting });
    mocks.updateChatSetting.mockResolvedValue({ data: savedSetting });
    const onError = vi.fn();

    const firstProvider = renderHook(() => ({ ...useUserSetting(), ...useSettingMutations() }), {
      wrapper: sessionWrapper,
    });
    await waitFor(() => expect(firstProvider.result.current.isLoading).toBe(false));

    vi.useFakeTimers();
    try {
      act(() =>
        firstProvider.result.current.enqueueChatModelViewPatch(
          { groupingMode: "family" },
          firstProvider.result.current.updateChatSetting,
          onError,
        ),
      );
      await act(async () => {
        await vi.advanceTimersByTimeAsync(250);
        await Promise.resolve();
        await Promise.resolve();
      });
      expect(mocks.updateChatSetting).toHaveBeenCalledTimes(1);
      await act(async () => {
        await Promise.resolve();
        await Promise.resolve();
      });
      expect(firstProvider.result.current.setting.settings.chat.chat_model_view?.grouping_mode).toBe("family");
      firstProvider.unmount();
    } finally {
      vi.useRealTimers();
    }

    const remountedProvider = renderHook(() => useUserSetting(), { wrapper: sessionWrapper });
    await waitFor(() =>
      expect(remountedProvider.result.current.setting.settings.chat.chat_model_view?.grouping_mode).toBe("family"),
    );
    expect(
      queryClient.getQueryData<UserSettingResponse>(CACHE_KEYS.USER_SETTINGS)?.settings?.chat?.chat_model_view,
    ).toMatchObject({ grouping_mode: "family" });
    expect(mocks.getSettings).toHaveBeenCalledTimes(2);
    remountedProvider.unmount();
  });

  it("reconciles a remote snapshot after a failed local save", async () => {
    const remote = remoteSetting();
    mocks.getSettings
      .mockResolvedValueOnce({ data: { timezone: "UTC", model_preferences: null } })
      .mockResolvedValueOnce({ data: remote });
    const failedSave = createDeferred<UserSettingResponse>();
    const save = vi.fn().mockReturnValue(failedSave.promise);
    const onError = vi.fn();
    const { result } = renderHook(() => useUserSetting(), { wrapper });
    await waitFor(() => expect(mocks.getSettings).toHaveBeenCalledTimes(1));

    vi.useFakeTimers();
    try {
      act(() => result.current.enqueueChatModelViewPatch({ groupingMode: "family" }, save, onError));
      await act(async () => vi.advanceTimersByTimeAsync(250));
      act(() => result.current.syncSetting(remote));
      expect(result.current.setting.settings.chat.chat_model_view?.grouping_mode).toBe("family");
      failedSave.reject(new Error("save failed"));
      await act(async () => {
        await Promise.resolve();
        await Promise.resolve();
        await Promise.resolve();
      });
      vi.useRealTimers();
      await waitFor(() => expect(result.current.setting.settings.chat.chat_model_view?.grouping_mode).toBe("provider"));
      expect(onError).toHaveBeenCalledTimes(1);
    } finally {
      vi.useRealTimers();
    }
  });

  it("reconciles a remote snapshot after a successful local save", async () => {
    const remote = remoteSetting();
    mocks.getSettings
      .mockResolvedValueOnce({ data: { timezone: "UTC", model_preferences: null } })
      .mockResolvedValueOnce({ data: remote });
    const savedResponse = createDeferred<UserSettingResponse>();
    const save = vi.fn().mockReturnValue(savedResponse.promise);
    const onError = vi.fn();
    const { result } = renderHook(() => useUserSetting(), { wrapper });
    await waitFor(() => expect(mocks.getSettings).toHaveBeenCalledTimes(1));

    vi.useFakeTimers();
    try {
      act(() => result.current.enqueueChatModelViewPatch({ groupingMode: "family" }, save, onError));
      await act(async () => vi.advanceTimersByTimeAsync(250));
      act(() => result.current.syncSetting(remote));
      expect(result.current.setting.settings.chat.chat_model_view?.grouping_mode).toBe("family");
      savedResponse.resolve({
        ...USER_SETTING_DEFAULTS,
        temporary_attachment_retention_hours: 1,
        settings: {
          ...USER_SETTING_DEFAULTS.settings,
          chat: {
            ...USER_SETTING_DEFAULTS.settings.chat,
            chat_model_view: { ...USER_SETTING_DEFAULTS.settings.chat.chat_model_view, grouping_mode: "family" },
          },
        },
      });
      await act(async () => {
        await Promise.resolve();
        await Promise.resolve();
        await Promise.resolve();
      });
      vi.useRealTimers();
      await waitFor(() => expect(result.current.setting.settings.chat.chat_model_view?.grouping_mode).toBe("provider"));
      expect(onError).not.toHaveBeenCalled();
    } finally {
      vi.useRealTimers();
    }
  });
});
