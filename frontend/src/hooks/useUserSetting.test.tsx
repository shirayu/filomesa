import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, renderHook, waitFor } from "@testing-library/react";
import { type ReactNode, StrictMode, useState } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { NotificationPortProvider } from "@/hooks/useNotifications";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type { UserSettingResponse } from "@/types/api/types.gen";
import type { NotificationPort } from "@/types/notifications";
import { UserSettingProvider, useUserSetting } from "./useUserSetting";

const mocks = vi.hoisted(() => ({
  getSettings: vi.fn(),
  notify: vi.fn(),
  subscribeCrossTabEvent: vi.fn(),
  unsubscribeCrossTabEvent: vi.fn(),
}));

vi.mock("@/hooks/useUserSetting", async () => {
  const actual = await vi.importActual<typeof import("./useUserSetting")>("./useUserSetting");
  return actual;
});

vi.mock("@/types/api", () => ({
  getUserSettingsApiUsersMeSettingsGet: (...args: unknown[]) => mocks.getSettings(...args),
}));

vi.mock("@/features/notifications/NotificationProvider", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/features/notifications/NotificationProvider")>();
  return {
    ...actual,
    useNotificationActions: () => ({ notify: (...args: Parameters<typeof mocks.notify>) => mocks.notify(...args) }),
  };
});

vi.mock("@/lib/api-client", () => ({
  apiClient: {},
}));

vi.mock("@/services/crossTabEventBus", () => ({
  crossTabEventService: {
    subscribe: (...args: unknown[]) => mocks.subscribeCrossTabEvent(...args),
  },
}));

const wrapper = ({ children }: { children: ReactNode }) => {
  const [queryClient] = useState(() => new QueryClient({ defaultOptions: { queries: { retry: false } } }));
  return (
    <QueryClientProvider client={queryClient}>
      <NotificationPortProvider value={testNotificationPort}>
        <UserSettingProvider>{children}</UserSettingProvider>
      </NotificationPortProvider>
    </QueryClientProvider>
  );
};

const testNotificationPort: NotificationPort = {
  actions: {
    notify: (event) => {
      mocks.notify(event);
      return "notification-id";
    },
    reportOperationFailure: () => "notification-id",
    dismiss: () => undefined,
    markRead: () => undefined,
    clearAll: () => undefined,
    clearRead: () => undefined,
    clearBySource: () => undefined,
    activateScope: () => undefined,
    deactivateScope: () => true,
    promoteScope: () => true,
  },
  useApiErrorHandler: () => {
    throw new Error("not used in this test");
  },
  useChatNotificationScope: () => undefined,
  setSettings: () => undefined,
  normalizeError: () => {
    throw new Error("not used in this test");
  },
};

describe("useUserSetting", () => {
  beforeEach(() => {
    mocks.getSettings.mockReset();
    mocks.notify.mockReset();
    mocks.subscribeCrossTabEvent.mockReset();
    mocks.unsubscribeCrossTabEvent.mockReset();
    mocks.subscribeCrossTabEvent.mockReturnValue(mocks.unsubscribeCrossTabEvent);
  });

  it("throws when used outside of provider", () => {
    expect(() => renderHook(() => useUserSetting())).toThrow("useUserSetting must be used within UserSettingProvider");
  });

  it("loads settings and maps defaults", async () => {
    mocks.getSettings.mockResolvedValue({
      data: {
        settings: {
          display: { timezone: "UTC" },
          chat: {
            title_generation: {
              auto_title_generation_enabled: false,
              title_generation_media_enabled: false,
              title_generation_model_enabled: false,
              auto_title_generation_prompt: "prompt",
              auto_multiple_title_generation_prompt: null,
              auto_multiple_title_generation_max_tokens: 800,
              title_generation_context_max_chars: 3000,
            },
            composer_text_draft_persistence_enabled: true,
            session_display: {
              show_generation_time: true,
              keep_generation_time_after_completion: false,
              show_session_message_count: false,
              show_session_preview: false,
            },
            export: {
              chat_export_format: "json",
              chat_export_scope: USER_SETTING_DEFAULTS.settings.chat.export.chat_export_scope,
            },
          },
          model_runtime: { default_model: "gpt-4" },
        },
        model_preferences: null,
        temporary_attachment_retention_hours: 6,
      },
    });

    const { result } = renderHook(() => useUserSetting(), { wrapper });

    await waitFor(() => expect(result.current.setting.settings.display.timezone).toBe("UTC"));
    expect(result.current.setting.settings.chat.export.chat_export_format).toBe("json");
    expect(result.current.setting.temporary_attachment_retention_hours).toBe(6);
    expect(mocks.getSettings).toHaveBeenCalledTimes(1);
  });

  it("falls back to default message and attachment limits when server omits them", async () => {
    mocks.getSettings.mockResolvedValue({
      data: { settings: { display: { timezone: "UTC" } }, model_preferences: null },
    });

    const { result } = renderHook(() => useUserSetting(), { wrapper });

    await waitFor(() => expect(result.current.setting.settings.display.timezone).toBe("UTC"));
    expect(result.current.setting.message_text_max_bytes).toBe(1_048_576);
    expect(result.current.setting.settings.attachments.long_text_paste_auto_attach_threshold_bytes).toBe(3072);
    expect(result.current.setting.temporary_attachment_retention_hours).toBe(1);
  });

  it("preserves null long-text paste threshold as disabled", async () => {
    mocks.getSettings.mockResolvedValue({
      data: {
        settings: {
          display: { timezone: "UTC" },
          attachments: { long_text_paste_auto_attach_threshold_bytes: null },
        },
        model_preferences: null,
      },
    });

    const { result } = renderHook(() => useUserSetting(), { wrapper });

    await waitFor(() => expect(result.current.setting.settings.display.timezone).toBe("UTC"));
    expect(result.current.setting.settings.attachments.long_text_paste_auto_attach_threshold_bytes).toBeNull();
  });

  it("syncs a full snapshot response after a region update", async () => {
    mocks.getSettings.mockResolvedValue({ data: null });

    const { result } = renderHook(() => useUserSetting(), { wrapper });
    await waitFor(() => expect(result.current.isLoading).toBe(false));

    act(() => {
      result.current.syncSetting({
        settings: {
          display: { timezone: "UTC" },
          chat: {
            title_generation: {
              auto_title_generation_enabled: true,
              title_generation_media_enabled: false,
              title_generation_model_enabled: false,
              auto_title_generation_prompt: "",
              auto_multiple_title_generation_prompt: "",
              auto_multiple_title_generation_max_tokens: 2000,
              title_generation_context_max_chars: 3000,
            },
            composer_text_draft_persistence_enabled: true,
            session_display: {
              session_open_scroll_position:
                USER_SETTING_DEFAULTS.settings.chat.session_display.session_open_scroll_position,
              show_generation_time: true,
              keep_generation_time_after_completion: false,
              show_session_message_count: false,
              show_session_preview: false,
            },
            chat_model_view: USER_SETTING_DEFAULTS.settings.chat.chat_model_view,
            export: {
              chat_export_format: "json",
              chat_export_scope: USER_SETTING_DEFAULTS.settings.chat.export.chat_export_scope,
            },
          },
          model_runtime: { default_model: null },
        },
        model_preferences: null,
        temporary_attachment_retention_hours: 24,
      });
    });

    expect(result.current.setting.settings.display.timezone).toBe("UTC");
    expect(result.current.setting.settings.chat.export.chat_export_format).toBe("json");
  });

  it("reports the initial setting fallback once without repeating on recovery reload failures", async () => {
    const consoleErrorSpy = vi.spyOn(console, "error").mockImplementation(() => undefined);
    mocks.getSettings.mockRejectedValue(new Error("client-secret-setting-load"));

    const { result } = renderHook(() => useUserSetting(), { wrapper });

    await waitFor(() => expect(result.current.isLoading).toBe(false));
    expect(mocks.notify).toHaveBeenCalledTimes(1);
    expect(mocks.notify).toHaveBeenCalledWith({
      kind: "background-degradation",
      level: "warning",
      source: "settings",
      message: "Settings could not be loaded. Default settings are being used.",
      dedupeKey: "user-setting-bootstrap-fallback",
    });
    expect(JSON.stringify(mocks.notify.mock.calls)).not.toContain("client-secret-setting-load");

    act(() => {
      window.dispatchEvent(new Event("focus"));
    });
    await waitFor(() => expect(mocks.getSettings).toHaveBeenCalledTimes(2));
    expect(mocks.notify).toHaveBeenCalledTimes(1);
    consoleErrorSpy.mockRestore();
  });

  it("reloads on cross-tab hints and removes the subscription on unmount", async () => {
    mocks.getSettings
      .mockResolvedValueOnce({ data: { settings: { display: { timezone: "UTC" } }, model_preferences: null } })
      .mockResolvedValueOnce({ data: { timezone: "localtime", model_preferences: null } });

    const { result, unmount } = renderHook(() => useUserSetting(), { wrapper });
    await waitFor(() => expect(result.current.setting.settings.display.timezone).toBe("UTC"));

    const settingsChangedSubscription = mocks.subscribeCrossTabEvent.mock.calls.find(
      ([eventType]) => eventType === "settings.changed",
    );
    expect(settingsChangedSubscription).toBeDefined();
    if (!settingsChangedSubscription) {
      throw new Error("settings.changed subscription was not registered");
    }

    act(() => {
      (settingsChangedSubscription[1] satisfies () => void)();
    });

    await waitFor(() => expect(result.current.setting.settings.display.timezone).toBe("localtime"));

    unmount();
    expect(mocks.unsubscribeCrossTabEvent).toHaveBeenCalledTimes(1);
  });

  it("recovers missed events on visible and focus transitions but not while hidden", async () => {
    mocks.getSettings.mockResolvedValue({
      data: { settings: { display: { timezone: "UTC" } }, model_preferences: null },
    });
    const visibilityState = vi.spyOn(document, "visibilityState", "get");

    const { result, unmount } = renderHook(() => useUserSetting(), { wrapper });
    await waitFor(() => expect(result.current.isLoading).toBe(false));
    expect(mocks.getSettings).toHaveBeenCalledTimes(1);

    visibilityState.mockReturnValue("hidden");
    act(() => {
      document.dispatchEvent(new Event("visibilitychange"));
      window.dispatchEvent(new Event("focus"));
    });
    expect(mocks.getSettings).toHaveBeenCalledTimes(1);

    visibilityState.mockReturnValue("visible");
    act(() => {
      document.dispatchEvent(new Event("visibilitychange"));
    });
    await waitFor(() => expect(mocks.getSettings).toHaveBeenCalledTimes(2));

    act(() => {
      window.dispatchEvent(new Event("focus"));
    });
    await waitFor(() => expect(mocks.getSettings).toHaveBeenCalledTimes(3));

    unmount();
    act(() => {
      document.dispatchEvent(new Event("visibilitychange"));
      window.dispatchEvent(new Event("focus"));
    });
    expect(mocks.getSettings).toHaveBeenCalledTimes(3);
    visibilityState.mockRestore();
  });

  it("coalesces simultaneous visibility and focus recovery into one settings request", async () => {
    let resolveSettings: (value: unknown) => void = () => undefined;
    const settingsResponse = new Promise((resolve) => {
      resolveSettings = resolve;
    });
    mocks.getSettings
      .mockResolvedValueOnce({ data: { settings: { display: { timezone: "UTC" } }, model_preferences: null } })
      .mockReturnValueOnce(settingsResponse);
    const visibilityState = vi.spyOn(document, "visibilityState", "get").mockReturnValue("visible");

    const { unmount } = renderHook(() => useUserSetting(), { wrapper });
    await waitFor(() => expect(mocks.getSettings).toHaveBeenCalledTimes(1));
    act(() => {
      document.dispatchEvent(new Event("visibilitychange"));
      window.dispatchEvent(new Event("focus"));
    });
    await waitFor(() => expect(mocks.getSettings).toHaveBeenCalledTimes(2));

    await act(async () => {
      resolveSettings({ data: { settings: { display: { timezone: "localtime" } }, model_preferences: null } });
      await settingsResponse;
    });
    unmount();
    visibilityState.mockRestore();
  });

  it("shares StrictMode bootstrap and cached settings across provider remounts", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    let resolveSettings: (value: unknown) => void = () => undefined;
    const settingsResponse = new Promise((resolve) => {
      resolveSettings = resolve;
    });
    mocks.getSettings.mockReturnValue(settingsResponse);

    const tree = () => (
      <StrictMode>
        <QueryClientProvider client={queryClient}>
          <NotificationPortProvider value={testNotificationPort}>
            <UserSettingProvider>{null}</UserSettingProvider>
          </NotificationPortProvider>
        </QueryClientProvider>
      </StrictMode>
    );
    const rendered = render(tree());
    await waitFor(() => expect(mocks.getSettings).toHaveBeenCalledTimes(1));
    await act(async () => {
      resolveSettings({ data: { settings: { display: { timezone: "UTC" } }, model_preferences: null } });
      await settingsResponse;
    });
    rendered.unmount();
    render(tree());
    expect(mocks.getSettings).toHaveBeenCalledTimes(1);
  });

  it("shares concurrent explicit reloads through the settings query cache", async () => {
    let resolveReload: (value: unknown) => void = () => undefined;
    const reloadResponse = new Promise((resolve) => {
      resolveReload = resolve;
    });
    mocks.getSettings
      .mockResolvedValueOnce({
        data: {
          settings: {
            display: { timezone: "UTC" },
            chat: { title_generation: { auto_multiple_title_generation_max_tokens: 10 } },
          },
          model_preferences: null,
        },
      })
      .mockReturnValueOnce(reloadResponse);

    const { result } = renderHook(() => useUserSetting(), { wrapper });
    await waitFor(() => expect(result.current.setting.settings.display.timezone).toBe("UTC"));

    let firstReload: Promise<void> | undefined;
    let secondReload: Promise<void> | undefined;
    act(() => {
      firstReload = result.current.reloadSetting();
      secondReload = result.current.reloadSetting();
    });

    await act(async () => {
      resolveReload({
        data: {
          settings: {
            display: { timezone: "UTC" },
            chat: { title_generation: { auto_multiple_title_generation_max_tokens: 20 } },
          },
          model_preferences: null,
        },
      });
      await Promise.all([firstReload, secondReload]);
    });
    expect(result.current.setting.settings.chat.title_generation.auto_multiple_title_generation_max_tokens).toBe(20);
    expect(mocks.getSettings).toHaveBeenCalledTimes(2);
  });

  it("keeps a saved snapshot when an older bootstrap GET completes afterward", async () => {
    let resolveOldRequest: (value: unknown) => void = () => undefined;
    const oldRequest = new Promise((resolve) => {
      resolveOldRequest = resolve;
    });
    mocks.getSettings.mockReturnValueOnce(oldRequest);
    const { result } = renderHook(() => useUserSetting(), { wrapper });
    await waitFor(() => expect(mocks.getSettings).toHaveBeenCalledTimes(1));

    const savedSetting: UserSettingResponse = {
      ...USER_SETTING_DEFAULTS,
      temporary_attachment_retention_hours: 1,
      settings: {
        ...USER_SETTING_DEFAULTS.settings,
        display: { ...USER_SETTING_DEFAULTS.settings.display, timezone: "localtime" },
      },
    };
    act(() => result.current.syncSetting(savedSetting));

    await act(async () => {
      resolveOldRequest({
        data: {
          ...USER_SETTING_DEFAULTS,
          temporary_attachment_retention_hours: 1,
          settings: {
            ...USER_SETTING_DEFAULTS.settings,
            display: { ...USER_SETTING_DEFAULTS.settings.display, timezone: "UTC" },
          },
        },
      });
      await oldRequest;
    });

    expect(result.current.setting.settings.display.timezone).toBe("localtime");
  });

  it("does not apply an old user's request after the authenticated query cache is cleared", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    let resolveOldRequest: (value: unknown) => void = () => undefined;
    const oldRequest = new Promise((resolve) => {
      resolveOldRequest = resolve;
    });
    mocks.getSettings
      .mockReturnValueOnce(oldRequest)
      .mockResolvedValueOnce({ data: { settings: { display: { timezone: "localtime" } }, model_preferences: null } });
    const sessionWrapper = ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={queryClient}>
        <NotificationPortProvider value={testNotificationPort}>
          <UserSettingProvider>{children}</UserSettingProvider>
        </NotificationPortProvider>
      </QueryClientProvider>
    );

    const oldSession = renderHook(() => useUserSetting(), { wrapper: sessionWrapper });
    await waitFor(() => expect(mocks.getSettings).toHaveBeenCalledTimes(1));
    act(() => queryClient.clear());
    oldSession.unmount();

    const newSession = renderHook(() => useUserSetting(), { wrapper: sessionWrapper });
    await waitFor(() => expect(newSession.result.current.setting.settings.display.timezone).toBe("localtime"));
    await act(async () => {
      resolveOldRequest({ data: { settings: { display: { timezone: "UTC" } }, model_preferences: null } });
      await oldRequest;
    });

    expect(newSession.result.current.setting.settings.display.timezone).toBe("localtime");
    expect(mocks.getSettings).toHaveBeenCalledTimes(2);
    newSession.unmount();
  });

  it("keeps the applied snapshot on no-data, error responses, and rejected reloads", async () => {
    mocks.getSettings.mockResolvedValueOnce({
      data: { settings: { display: { timezone: "UTC" } }, model_preferences: null },
    });
    const { result } = renderHook(() => useUserSetting(), { wrapper });
    await waitFor(() => expect(result.current.isLoading).toBe(false));

    mocks.getSettings.mockResolvedValueOnce({ data: null });
    await act(async () => {
      await result.current.reloadSetting();
    });
    expect(result.current.setting.settings.display.timezone).toBe("UTC");

    mocks.getSettings.mockResolvedValueOnce({ error: { detail: "server error" } });
    await act(async () => {
      await result.current.reloadSetting();
    });
    expect(result.current.setting.settings.display.timezone).toBe("UTC");

    const consoleErrorSpy = vi.spyOn(console, "error").mockImplementation(() => undefined);
    mocks.getSettings.mockRejectedValueOnce(new Error("network error"));

    await expect(
      act(async () => {
        await result.current.reloadSetting();
      }),
    ).rejects.toThrow("network error");

    expect(result.current.setting.settings.display.timezone).toBe("UTC");
    consoleErrorSpy.mockRestore();
  });
});
