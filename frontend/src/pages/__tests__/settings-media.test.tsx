import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type React from "react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useUserSetting } from "@/hooks/useUserSetting";
import { SettingsMediaPage } from "@/pages/settings/media/root";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import { trustedByteSize, trustedDurationSeconds } from "@/types/semantic-types.gen";

vi.mock("react-i18next", () => ({
  useTranslation: () => ({ t: (key: string) => key }),
}));

vi.mock("@/hooks/useUserSetting", () => ({ useUserSetting: vi.fn() }));

const mockNotify = vi.fn();
const mockReportOperationFailure = vi.fn();

vi.mock("@/features/notifications/NotificationProvider", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/features/notifications/NotificationProvider")>();
  return {
    ...actual,
    useNotificationActions: () => ({ notify: mockNotify, reportOperationFailure: mockReportOperationFailure }),
  };
});

const updateAttachmentsSetting = vi.fn();
const updateMediaCleanupSetting = vi.fn();

vi.mock("@/hooks/useSettingMutations", () => ({
  useSettingMutations: () => ({ updateAttachmentsSetting, updateMediaCleanupSetting }),
}));

type SettingState = ReturnType<typeof useUserSetting>["setting"];

type SettingOverrides = Partial<Omit<SettingState, "settings">> & {
  settings?: Partial<SettingState["settings"]>;
};

const buildSetting = (overrides: SettingOverrides = {}): SettingState => ({
  ...USER_SETTING_DEFAULTS,
  temporary_attachment_retention_hours: 24,
  ...overrides,
  settings: {
    ...USER_SETTING_DEFAULTS.settings,
    attachments: {
      long_text_paste_auto_attach_threshold_bytes: trustedByteSize(3072),
      client_image_resize_enabled: true,
      ...overrides.settings?.attachments,
    },
    media_cleanup: { ...USER_SETTING_DEFAULTS.settings.media_cleanup, ...overrides.settings?.media_cleanup },
  },
});

const renderInRouter = (ui: React.ReactElement) => render(<MemoryRouter>{ui}</MemoryRouter>);

describe("Media settings page", () => {
  const useUserSettingMock = vi.mocked(useUserSetting);

  beforeEach(() => {
    vi.clearAllMocks();
    updateAttachmentsSetting.mockResolvedValue(undefined);
    updateMediaCleanupSetting.mockResolvedValue(undefined);
    useUserSettingMock.mockReturnValue({
      setting: buildSetting(),
      syncSetting: vi.fn(),
      reloadSetting: vi.fn(),
      enqueueChatModelViewPatch: vi.fn(),
      isLoading: false,
    });
  });

  it("groups media settings like the admin media settings page", () => {
    renderInRouter(<SettingsMediaPage />);

    const imageProcessingHeading = screen.getByRole("heading", {
      name: "userSettings.sections.imageProcessing",
      level: 2,
    });
    expect(imageProcessingHeading).toBeInTheDocument();
    expect(imageProcessingHeading.parentElement?.parentElement?.parentElement?.parentElement).toHaveClass(
      "bg-fuchsia-100",
    );
    expect(
      screen.getByRole("heading", { name: "userSettings.sections.textAttachments", level: 2 }),
    ).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "userSettings.sections.mediaRetention", level: 2 })).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "userSettings.groups.clientImageResize", level: 3 }),
    ).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "userSettings.groups.attachments", level: 3 })).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "userSettings.groups.mediaCleanupPolicy", level: 3 }),
    ).toBeInTheDocument();
  });

  it("saves null when long pasted text auto-attach is disabled", async () => {
    const user = userEvent.setup();
    renderInRouter(<SettingsMediaPage />);

    await user.click(screen.getByLabelText("userSettings.fields.longTextPasteAutoAttachEnabled"));
    await user.click(screen.getByRole("button", { name: "common.actions.save" }));

    await waitFor(() =>
      expect(updateAttachmentsSetting).toHaveBeenCalledWith(
        expect.objectContaining({ long_text_paste_auto_attach_threshold_bytes: null }),
      ),
    );
  });

  it("saves the generated media cleanup policy and only renders allowed modes", async () => {
    const user = userEvent.setup();
    useUserSettingMock.mockReturnValue({
      setting: buildSetting({
        media_cleanup_policy_allowed_modes: ["inherit", "never", "immediate"],
        settings: { media_cleanup: { media_cleanup_policy: { mode: "inherit", delayed_seconds: null } } },
      }),
      syncSetting: vi.fn(),
      reloadSetting: vi.fn(),
      enqueueChatModelViewPatch: vi.fn(),
      isLoading: false,
    });

    renderInRouter(<SettingsMediaPage />);

    expect(
      screen.queryByRole("radio", { name: "userSettings.fields.mediaCleanupPolicyOptions.delayed" }),
    ).not.toBeInTheDocument();
    await user.click(screen.getByRole("radio", { name: "userSettings.fields.mediaCleanupPolicyOptions.immediate" }));
    await user.click(screen.getByRole("button", { name: "common.actions.save" }));

    await waitFor(() =>
      expect(updateMediaCleanupSetting).toHaveBeenCalledWith({
        media_cleanup_policy: { mode: "immediate", delayed_seconds: null },
      }),
    );
  });

  it("shows the effective cleanup behavior and administrator default", async () => {
    useUserSettingMock.mockReturnValue({
      setting: buildSetting({
        media_cleanup_policy_admin: { mode: "delayed", delayed_seconds: trustedDurationSeconds(86_400) },
        media_cleanup_policy_effective: { mode: "delayed", delayed_seconds: trustedDurationSeconds(86_400) },
        media_cleanup_policy_allowed_modes: ["inherit", "delayed", "immediate"],
        settings: { media_cleanup: { media_cleanup_policy: { mode: "inherit", delayed_seconds: null } } },
      }),
      syncSetting: vi.fn(),
      reloadSetting: vi.fn(),
      enqueueChatModelViewPatch: vi.fn(),
      isLoading: false,
    });

    renderInRouter(<SettingsMediaPage />);

    const group = (await screen.findByRole("heading", { name: "userSettings.groups.mediaCleanupPolicy" })).closest(
      "section",
    );
    expect(await screen.findByRole("radio", { name: /mediaCleanupPolicyOptions\.inherit/ })).toBeInTheDocument();
    expect(group).not.toHaveTextContent("userSettings.fields.mediaCleanupPolicyCurrentBehavior");
  });

  it("marks changed attachment fields without marking unchanged fields", async () => {
    const user = userEvent.setup();
    renderInRouter(<SettingsMediaPage />);

    const thresholdInput = screen.getByRole("spinbutton", {
      name: "userSettings.fields.longTextPasteAutoAttachThresholdBytes",
    });
    await user.clear(thresholdInput);
    await user.type(thresholdInput, "4096");

    expect(screen.getByText("userSettings.fields.longTextPasteAutoAttachThresholdBytes")).toHaveClass(
      "text-destructive",
    );
    expect(thresholdInput).toHaveAttribute("data-dirty", "true");
    expect(screen.getByLabelText("userSettings.fields.longTextPasteAutoAttachEnabled")).not.toHaveAttribute(
      "data-dirty",
    );
  });
});
