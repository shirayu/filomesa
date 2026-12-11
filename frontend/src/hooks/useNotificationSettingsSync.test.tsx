import { render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { NotificationProvider } from "@/features/notifications/NotificationProvider";
import {
  NotificationSettingsProvider,
  useNotificationSettingsContext,
} from "@/features/notifications/NotificationSettingsProvider";
import type { UserSetting } from "@/hooks/useUserSetting";
import { useUserSetting } from "@/hooks/useUserSetting";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import { NotificationSettingsSync } from "./useNotificationSettingsSync";

vi.mock("@/hooks/useUserSetting", () => ({
  useUserSetting: vi.fn(),
}));

const mockUseUserSetting = vi.mocked(useUserSetting);

const SettingsProbe = ({ onSettings }: { onSettings: (settings: unknown) => void }) => {
  const { settings } = useNotificationSettingsContext();
  onSettings(settings);
  return null;
};

describe("NotificationSettingsSync", () => {
  it("pushes the setting's notification_settings into NotificationSettingsProvider", () => {
    mockUseUserSetting.mockReturnValue({
      setting: {
        ...USER_SETTING_DEFAULTS,
        settings: {
          ...USER_SETTING_DEFAULTS.settings,
          notifications: {
            notification_settings: {
              ...USER_SETTING_DEFAULTS.settings.notifications.notification_settings,
              show_success_toasts: false,
            },
          },
        },
        temporary_attachment_retention_hours: 1,
      } satisfies UserSetting,
      syncSetting: vi.fn(),
      reloadSetting: vi.fn(),
      enqueueChatModelViewPatch: vi.fn(),
      isLoading: false,
    });

    const observed: unknown[] = [];

    render(
      <NotificationSettingsProvider>
        <NotificationProvider>
          <NotificationSettingsSync />
          <SettingsProbe onSettings={(s) => observed.push(s)} />
        </NotificationProvider>
      </NotificationSettingsProvider>,
    );

    expect(observed.at(-1)).toMatchObject({ show_success_toasts: false });
  });
});
