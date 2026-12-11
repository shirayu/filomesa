import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { VisualCategory } from "@/constants/visual-categories";
import { SESSION_OPEN_SCROLL_POSITION } from "@/types/api/contracts.gen";
import { ChatDisplaySettings, type ChatDisplaySettingsValues } from "./ChatDisplaySettings";

const t = (key: string) => key;

const chatCategory: VisualCategory = "chat";

const defaultSettings: ChatDisplaySettingsValues = {
  sessionOpenScrollPosition: SESSION_OPEN_SCROLL_POSITION.TOP,
  showGenerationTime: true,
  keepGenerationTimeAfterCompletion: false,
};

const defaultProps = {
  settings: defaultSettings,
  category: chatCategory,
  onSettingChange: vi.fn(),
  t,
};

const renderSettings = (overrides: Partial<typeof defaultProps> = {}) => {
  const props = { ...defaultProps, ...overrides };
  return { props, ...render(<ChatDisplaySettings {...props} />) };
};

describe("ChatDisplaySettings", () => {
  it("renders section heading", () => {
    renderSettings();
    expect(screen.getByText("userSettings.groups.chatDisplay")).toBeInTheDocument();
  });

  it("reflects session open scroll position and exposes generated options", async () => {
    const user = userEvent.setup();
    const onSettingChange = vi.fn();
    renderSettings({ onSettingChange });

    expect(
      screen.getByRole("radio", { name: "userSettings.fields.sessionOpenScrollPositionOptions.top" }),
    ).toBeChecked();
    await user.click(
      screen.getByRole("radio", { name: "userSettings.fields.sessionOpenScrollPositionOptions.bottom" }),
    );

    expect(onSettingChange).toHaveBeenCalledWith("sessionOpenScrollPosition", SESSION_OPEN_SCROLL_POSITION.BOTTOM);
  });

  it("reflects showGenerationTime state in checkbox", () => {
    renderSettings({ settings: { ...defaultSettings, showGenerationTime: false } });
    expect(screen.getByRole("checkbox", { name: /userSettings\.fields\.showGenerationTime/i })).not.toBeChecked();
  });

  it("calls onSettingChange when show-generation-time checkbox is toggled", async () => {
    const user = userEvent.setup();
    const onSettingChange = vi.fn();
    renderSettings({ settings: { ...defaultSettings, showGenerationTime: false }, onSettingChange });
    await user.click(screen.getByRole("checkbox", { name: /userSettings\.fields\.showGenerationTime/i }));
    expect(onSettingChange).toHaveBeenCalledWith("showGenerationTime", true);
  });

  it("disables keepGenerationTime checkbox when showGenerationTime is false", () => {
    renderSettings({ settings: { ...defaultSettings, showGenerationTime: false } });
    expect(
      screen.getByRole("checkbox", { name: /userSettings\.fields\.keepGenerationTimeAfterCompletion/i }),
    ).toBeDisabled();
  });

  it("enables keepGenerationTime checkbox when showGenerationTime is true", () => {
    renderSettings({ settings: { ...defaultSettings, showGenerationTime: true } });
    expect(
      screen.getByRole("checkbox", { name: /userSettings\.fields\.keepGenerationTimeAfterCompletion/i }),
    ).not.toBeDisabled();
  });

  it("calls onSettingChange when keepGenerationTime checkbox is toggled", async () => {
    const user = userEvent.setup();
    const onSettingChange = vi.fn();
    renderSettings({
      settings: { ...defaultSettings, showGenerationTime: true, keepGenerationTimeAfterCompletion: false },
      onSettingChange,
    });
    await user.click(
      screen.getByRole("checkbox", { name: /userSettings\.fields\.keepGenerationTimeAfterCompletion/i }),
    );
    expect(onSettingChange).toHaveBeenCalledWith("keepGenerationTimeAfterCompletion", true);
  });
});
