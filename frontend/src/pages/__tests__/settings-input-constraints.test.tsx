import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type React from "react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useUserSetting } from "@/hooks/useUserSetting";
import { SettingsMediaPage } from "@/pages/settings/media/root";
import { SettingsNotificationsPage } from "@/pages/settings/notifications/root";
import { SettingsTitleGenerationPage } from "@/pages/settings/title-generation/root";
import { userSettingsInputConstraintFixtures } from "@/test/utils/settings-input-constraints.user.fixture";
import { buildSetting } from "@/test/utils/user-setting-state.fixture";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import { trustedDurationSeconds } from "@/types/semantic-types.gen";

vi.mock("react-i18next", () => ({
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

vi.mock("@/hooks/useUserSetting", () => ({
  useUserSetting: vi.fn(),
}));

vi.mock("@/features/settings/user/components/TitleGenerationModelSettings", () => ({
  TitleGenerationModelSettings: () => <div data-testid="title-generation-model-settings" />,
}));

const updateAttachmentsSetting = vi.fn();
const updateChatSetting = vi.fn();
const updateMediaCleanupSetting = vi.fn();
const updateNotificationsSetting = vi.fn();

vi.mock("@/hooks/useSettingMutations", () => ({
  useSettingMutations: () => ({
    updateDisplaySetting: vi.fn(),
    updateAttachmentsSetting,
    updateChatSetting,
    updateMediaCleanupSetting,
    updateNotificationsSetting,
  }),
}));

const renderInRouter = (ui: React.ReactElement) => render(<MemoryRouter>{ui}</MemoryRouter>);

function requireUserInputFixture(field: string) {
  const fixture = userSettingsInputConstraintFixtures.find((candidate) => candidate.field === field);
  if (!fixture) throw new Error(`Missing user input fixture: ${field}`);
  return fixture;
}

describe("Settings input constraints", () => {
  const useUserSettingMock = vi.mocked(useUserSetting);

  beforeEach(() => {
    vi.clearAllMocks();
    updateAttachmentsSetting.mockResolvedValue(undefined);
    updateChatSetting.mockResolvedValue(undefined);
    updateMediaCleanupSetting.mockResolvedValue(undefined);
    updateNotificationsSetting.mockResolvedValue(undefined);
    useUserSettingMock.mockReturnValue({
      setting: buildSetting(),
      syncSetting: vi.fn(),
      reloadSetting: vi.fn(),
      enqueueChatModelViewPatch: vi.fn(),
      isLoading: false,
    });
  });

  it("rejects an invalid user chat numeric setting before save", async () => {
    const user = userEvent.setup();
    useUserSettingMock.mockReturnValue({
      setting: buildSetting({
        settings: {
          chat: {
            title_generation: {
              ...USER_SETTING_DEFAULTS.settings.chat.title_generation,
              auto_title_generation_enabled: true,
            },
          },
        },
      }),
      syncSetting: vi.fn(),
      reloadSetting: vi.fn(),
      enqueueChatModelViewPatch: vi.fn(),
      isLoading: false,
    });

    renderInRouter(<SettingsTitleGenerationPage />);

    const fixture = requireUserInputFixture("auto_multiple_title_generation_max_tokens");
    const input = screen.getByRole("spinbutton", {
      name: "userSettings.fields.autoMultipleTitleGenerationMaxTokens",
    });
    expect(input).toHaveAttribute("min", String(fixture.min));
    expect(input).toHaveAttribute("max", String(fixture.max));
    expect(input).toHaveAttribute("step", String(fixture.step));
    fireEvent.change(input, { target: { value: String(fixture.invalidValues[0]) } });

    await waitFor(() => expect(screen.getByRole("button", { name: "common.actions.save" })).toBeDisabled());
    await user.click(screen.getByRole("button", { name: "common.actions.save" }));
    expect(updateChatSetting).not.toHaveBeenCalled();
  });

  it("rejects an invalid attachment threshold before save", async () => {
    const user = userEvent.setup();
    renderInRouter(<SettingsMediaPage />);

    const fixture = requireUserInputFixture("long_text_paste_auto_attach_threshold_bytes");
    const input = screen.getByRole("spinbutton", {
      name: "userSettings.fields.longTextPasteAutoAttachThresholdBytes",
    });
    expect(input).toHaveAttribute("min", String(fixture.min));
    expect(input).toHaveAttribute("step", String(fixture.step));
    fireEvent.change(input, { target: { value: String(fixture.invalidValues[0]) } });

    await waitFor(() => expect(screen.getByRole("button", { name: "common.actions.save" })).toBeDisabled());
    await user.click(screen.getByRole("button", { name: "common.actions.save" }));
    expect(updateAttachmentsSetting).not.toHaveBeenCalled();
  });

  it("rejects an invalid notification history limit before save", async () => {
    const user = userEvent.setup();
    renderInRouter(<SettingsNotificationsPage />);

    const fixture = requireUserInputFixture("notification_settings.history_max_items");
    const input = screen.getByRole("spinbutton", {
      name: "userSettings.fields.notificationHistoryMaxItems",
    });
    expect(input).toHaveAttribute("min", String(fixture.min));
    expect(input).toHaveAttribute("max", String(fixture.max));
    expect(input).toHaveAttribute("step", String(fixture.step));
    fireEvent.change(input, { target: { value: String(fixture.invalidValues[0]) } });

    await waitFor(() => expect(screen.getByRole("button", { name: "common.actions.save" })).toBeDisabled());
    await user.click(screen.getByRole("button", { name: "common.actions.save" }));
    expect(updateNotificationsSetting).not.toHaveBeenCalled();
  });

  it("rejects an invalid delayed cleanup value before save", async () => {
    const user = userEvent.setup();
    useUserSettingMock.mockReturnValue({
      setting: buildSetting({
        settings: {
          media_cleanup: { media_cleanup_policy: { mode: "delayed", delayed_seconds: trustedDurationSeconds(60) } },
        },
      }),
      syncSetting: vi.fn(),
      reloadSetting: vi.fn(),
      enqueueChatModelViewPatch: vi.fn(),
      isLoading: false,
    });

    renderInRouter(<SettingsMediaPage />);

    const fixture = requireUserInputFixture("media_cleanup_policy.delayed_seconds");
    const input = screen.getByRole("spinbutton", {
      name: "userSettings.fields.mediaCleanupPolicyDelayedSeconds",
    });
    expect(input).toHaveAttribute("min", String(fixture.min));
    expect(input).toHaveAttribute("step", String(fixture.step));
    fireEvent.change(input, { target: { value: String(fixture.invalidValues[0]) } });

    await waitFor(() => expect(screen.getByRole("button", { name: "common.actions.save" })).toBeDisabled());
    await user.click(screen.getByRole("button", { name: "common.actions.save" }));
    expect(updateMediaCleanupSetting).not.toHaveBeenCalled();
  });
});
