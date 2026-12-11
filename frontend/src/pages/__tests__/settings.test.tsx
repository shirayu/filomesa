import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type React from "react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useUserSetting } from "@/hooks/useUserSetting";
import { SettingsChatPage } from "@/pages/settings/chat/root";
import { SettingsDisplayPage } from "@/pages/settings/display/root";
import { SettingsPage } from "@/pages/settings/root";
import { SettingsTitleGenerationPage } from "@/pages/settings/title-generation/root";
import { buildSetting } from "@/test/utils/user-setting-state.fixture";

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

const mockNotify = vi.fn();
const mockReportOperationFailure = vi.fn();

vi.mock("@/hooks/useNotifications", () => ({
  useNotificationActions: () => ({ notify: mockNotify }),
}));
vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({
    handleError: (error: unknown, message: string) => mockReportOperationFailure(error, message),
  }),
}));

const updateDisplaySetting = vi.fn();
const updateAttachmentsSetting = vi.fn();
const updateChatSetting = vi.fn();
const updateMediaCleanupSetting = vi.fn();
const updateNotificationsSetting = vi.fn();

vi.mock("@/hooks/useSettingMutations", () => ({
  useSettingMutations: () => ({
    updateDisplaySetting,
    updateAttachmentsSetting,
    updateChatSetting,
    updateMediaCleanupSetting,
    updateNotificationsSetting,
  }),
}));

const renderInRouter = (ui: React.ReactElement) => render(<MemoryRouter>{ui}</MemoryRouter>);

describe("Settings pages", () => {
  const useUserSettingMock = vi.mocked(useUserSetting);

  beforeEach(() => {
    vi.clearAllMocks();
    updateDisplaySetting.mockResolvedValue(undefined);
    updateAttachmentsSetting.mockResolvedValue(undefined);
    updateChatSetting.mockResolvedValue(undefined);
    useUserSettingMock.mockReturnValue({
      setting: buildSetting(),
      syncSetting: vi.fn(),
      reloadSetting: vi.fn(),
      enqueueChatModelViewPatch: vi.fn(),
      isLoading: false,
    });
  });

  it("renders the dashboard category links", () => {
    renderInRouter(<SettingsPage />);

    expect(screen.getByText("userSettings.dashboard.cards./settings/display.title")).toBeInTheDocument();
    expect(screen.getByText("userSettings.dashboard.cards./settings/chat.title")).toBeInTheDocument();
    expect(screen.getByText("userSettings.dashboard.cards./settings/title-generation.title")).toBeInTheDocument();
    expect(screen.getByText("userSettings.dashboard.cards./settings/media.title")).toBeInTheDocument();
    expect(screen.queryByText("userSettings.dashboard.cards./settings/attachments.title")).not.toBeInTheDocument();
    expect(screen.getByText("userSettings.dashboard.cards./settings/notifications.title")).toBeInTheDocument();
    expect(screen.getByText("userSettings.dashboard.cards./settings/profile.title")).toBeInTheDocument();
    expect(screen.getByText("userSettings.dashboard.cards./settings/password.title")).toBeInTheDocument();
    expect(screen.getByText("userSettings.dashboard.cards./settings/sessions.title")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "models.area.title" })).toHaveAttribute("href", "/models");
    expect(screen.getByRole("link", { name: "navigation.myMedia" })).toHaveAttribute("href", "/media");
    expect(screen.getByRole("link", { name: "navigation.exports" })).toHaveAttribute("href", "/chat/export");
  });

  it("saves the display region independently", async () => {
    const user = userEvent.setup();
    renderInRouter(<SettingsDisplayPage />);

    await user.click(screen.getByRole("combobox", { name: "userSettings.fields.timezone" }));
    await user.click(await screen.findByText("userSettings.fields.timezoneOptions.UTC"));
    await user.click(screen.getByRole("button", { name: "common.actions.save" }));

    await waitFor(() => expect(updateDisplaySetting).toHaveBeenCalledWith({ timezone: "UTC" }));
    expect(mockNotify).toHaveBeenCalledWith({
      kind: "user-message",
      level: "success",
      source: "settings",
      message: "userSettings.messages.saved",
    });
  });

  it("marks only changed display fields as unsaved", async () => {
    const user = userEvent.setup();
    renderInRouter(<SettingsDisplayPage />);

    await user.click(screen.getByRole("combobox", { name: "userSettings.fields.timezone" }));
    await user.click(await screen.findByText("userSettings.fields.timezoneOptions.UTC"));

    expect(
      screen.getByRole("heading", { name: "userSettings.dashboard.cards./settings/display.title (Unsaved)" }),
    ).toBeInTheDocument();
    expect(screen.getByText("userSettings.dirty.unsaved")).toHaveClass("bg-destructive");
    expect(screen.getByText("userSettings.fields.timezone")).toHaveClass("text-destructive");
    expect(screen.getByRole("combobox", { name: "userSettings.fields.timezone" })).toHaveAttribute(
      "data-dirty",
      "true",
    );
  });

  it("saves the chat session opening position independently", async () => {
    const user = userEvent.setup();
    renderInRouter(<SettingsChatPage />);

    await user.click(
      screen.getByRole("radio", { name: "userSettings.fields.sessionOpenScrollPositionOptions.bottom" }),
    );
    await user.click(screen.getByRole("button", { name: "common.actions.save" }));

    await waitFor(() =>
      expect(updateChatSetting).toHaveBeenCalledWith(
        expect.objectContaining({
          session_display: expect.objectContaining({ session_open_scroll_position: "bottom" }),
        }),
      ),
    );
  });

  it("keeps title generation settings on their own chat-setting page", async () => {
    const user = userEvent.setup();
    renderInRouter(<SettingsTitleGenerationPage />);

    expect(screen.getByTestId("title-generation-model-settings")).toBeInTheDocument();
    await user.click(screen.getByRole("checkbox", { name: "userSettings.fields.autoTitleGenerationEnabled" }));
    const contextLimit = screen.getByRole("spinbutton", {
      name: "userSettings.fields.titleGenerationContextMaxChars",
    });
    await user.clear(contextLimit);
    await user.type(contextLimit, "4500");
    expect(contextLimit).toHaveAttribute("data-dirty", "true");
    await user.click(screen.getByRole("button", { name: "common.actions.save" }));

    await waitFor(() =>
      expect(updateChatSetting).toHaveBeenCalledWith(
        expect.objectContaining({
          title_generation: expect.objectContaining({
            title_generation_model_enabled: false,
            auto_title_generation_enabled: true,
            title_generation_context_max_chars: 4500,
          }),
        }),
      ),
    );
  });

  it("does not render title generation fields on the chat settings page", () => {
    renderInRouter(<SettingsChatPage />);

    expect(screen.queryByRole("checkbox", { name: "userSettings.fields.autoTitleGenerationEnabled" })).toBeNull();
    expect(screen.queryByTestId("title-generation-model-settings")).toBeNull();
  });

  it("saves session list display settings independently", async () => {
    const user = userEvent.setup();
    renderInRouter(<SettingsChatPage />);

    await user.click(screen.getByRole("checkbox", { name: "userSettings.fields.showSessionMessageCount" }));
    await user.click(screen.getByRole("checkbox", { name: "userSettings.fields.showSessionPreview" }));
    await user.click(screen.getByRole("button", { name: "common.actions.save" }));

    await waitFor(() =>
      expect(updateChatSetting).toHaveBeenCalledWith(
        expect.objectContaining({
          session_display: expect.objectContaining({
            show_session_message_count: true,
            show_session_preview: true,
          }),
        }),
      ),
    );
  });

  it("saves the composer text draft persistence setting", async () => {
    const user = userEvent.setup();
    renderInRouter(<SettingsChatPage />);

    await user.click(screen.getByRole("checkbox", { name: "userSettings.fields.composerTextDraftPersistenceEnabled" }));
    await user.click(screen.getByRole("button", { name: "common.actions.save" }));

    await waitFor(() =>
      expect(updateChatSetting).toHaveBeenCalledWith(
        expect.objectContaining({ composer_text_draft_persistence_enabled: false }),
      ),
    );
  });

  it("marks changed session list display settings as unsaved", async () => {
    const user = userEvent.setup();
    renderInRouter(<SettingsChatPage />);

    await user.click(screen.getByRole("checkbox", { name: "userSettings.fields.showSessionPreview" }));

    expect(screen.getByText("userSettings.fields.showSessionPreview")).toHaveClass("text-destructive");
    expect(screen.getByRole("checkbox", { name: "userSettings.fields.showSessionPreview" })).toHaveAttribute(
      "data-dirty",
      "true",
    );
  });

  it("uses the generated default when the session opening position is unavailable", () => {
    const setting = buildSetting();
    Reflect.deleteProperty(setting.settings.chat.session_display, "session_open_scroll_position");
    useUserSettingMock.mockReturnValue({
      setting,
      syncSetting: vi.fn(),
      reloadSetting: vi.fn(),
      enqueueChatModelViewPatch: vi.fn(),
      isLoading: false,
    });

    renderInRouter(<SettingsChatPage />);

    expect(
      screen.getByRole("radio", { name: "userSettings.fields.sessionOpenScrollPositionOptions.top" }),
    ).toBeChecked();
  });

  it("marks the chat session opening position as unsaved", async () => {
    const user = userEvent.setup();
    renderInRouter(<SettingsChatPage />);

    await user.click(
      screen.getByRole("radio", { name: "userSettings.fields.sessionOpenScrollPositionOptions.bottom" }),
    );

    expect(screen.getByText("userSettings.fields.sessionOpenScrollPosition")).toHaveClass("text-destructive");
    expect(
      screen
        .getByRole("radiogroup", { name: "userSettings.fields.sessionOpenScrollPosition" })
        .closest('[data-dirty="true"]'),
    ).not.toBeNull();
  });

  it("shows an error toast when saving fails", async () => {
    const user = userEvent.setup();
    updateDisplaySetting.mockRejectedValueOnce(new Error("fail"));
    renderInRouter(<SettingsDisplayPage />);

    await user.click(screen.getByRole("combobox", { name: "userSettings.fields.timezone" }));
    await user.click(await screen.findByText("userSettings.fields.timezoneOptions.UTC"));
    await user.click(screen.getByRole("button", { name: "common.actions.save" }));

    await waitFor(() => expect(updateDisplaySetting).toHaveBeenCalled());
    expect(mockReportOperationFailure).toHaveBeenCalledWith(expect.any(Error), "userSettings.messages.saveError");
  });

  it("shows a confirmation dialog instead of discarding immediately when Discard is clicked", async () => {
    const user = userEvent.setup();
    const backSpy = vi.spyOn(window.history, "back").mockImplementation(() => undefined);
    renderInRouter(<SettingsDisplayPage />);

    await user.click(screen.getByRole("combobox", { name: "userSettings.fields.timezone" }));
    await user.click(await screen.findByText("userSettings.fields.timezoneOptions.UTC"));

    const toolbarDiscardButton = screen.getByRole("button", { name: "userSettings.dirty.discard" });
    await user.click(toolbarDiscardButton);

    expect(await screen.findByText("userSettings.dirty.title")).toBeInTheDocument();

    const confirmButton = within(screen.getByRole("alertdialog")).getByRole("button", {
      name: "userSettings.dirty.discard",
    });
    expect(confirmButton).toHaveClass("bg-destructive");
    expect(within(screen.getByRole("alertdialog")).getAllByRole("button")).toHaveLength(2);
    expect(screen.getByRole("button", { name: "userSettings.dirty.keepEditing", hidden: true })).toHaveClass("border");
    await user.click(confirmButton);

    await waitFor(() =>
      expect(screen.getByRole("combobox", { name: "userSettings.fields.timezone" })).toHaveTextContent(
        "userSettings.fields.timezoneOptions.localtime",
      ),
    );
    expect(backSpy).not.toHaveBeenCalled();
    expect(screen.queryByText("userSettings.dirty.title")).not.toBeInTheDocument();
  });

  it("confirms via the same dialog before following an in-app link when dirty", async () => {
    const user = userEvent.setup();
    renderInRouter(<SettingsDisplayPage />);

    await user.click(screen.getByRole("combobox", { name: "userSettings.fields.timezone" }));
    await user.click(await screen.findByText("userSettings.fields.timezoneOptions.UTC"));

    await user.click(screen.getByRole("link", { name: "userSettings.dashboard.back" }));

    expect(await screen.findByText("userSettings.dirty.title")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "userSettings.dirty.keepEditing", hidden: true }));
    expect(screen.queryByText("userSettings.dirty.title")).not.toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "userSettings.fields.timezone" })).toHaveTextContent(
      "userSettings.fields.timezoneOptions.UTC",
    );
  });

  it("confirms via the same dialog before browser history navigation when dirty", async () => {
    const user = userEvent.setup();
    const backSpy = vi.spyOn(window.history, "back").mockImplementation(() => undefined);
    renderInRouter(<SettingsDisplayPage />);

    await user.click(screen.getByRole("combobox", { name: "userSettings.fields.timezone" }));
    await user.click(await screen.findByText("userSettings.fields.timezoneOptions.UTC"));

    act(() => {
      window.dispatchEvent(new PopStateEvent("popstate"));
    });

    expect(await screen.findByText("userSettings.dirty.title")).toBeInTheDocument();
    backSpy.mockClear();

    const confirmButton = within(screen.getByRole("alertdialog")).getByRole("button", {
      name: "userSettings.dirty.discard",
    });
    await user.click(confirmButton);

    expect(backSpy).toHaveBeenCalledOnce();
    await waitFor(() =>
      expect(screen.getByRole("combobox", { name: "userSettings.fields.timezone" })).toHaveTextContent(
        "userSettings.fields.timezoneOptions.localtime",
      ),
    );
  });
});
