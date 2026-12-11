import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { VisualCategory } from "@/constants/visual-categories";
import { ChatHistorySettings, type ChatHistorySettingsValues } from "./ChatHistorySettings";

const t = (key: string) => key;

const chatCategory: VisualCategory = "chat";

const defaultSettings: ChatHistorySettingsValues = {
  showSessionMessageCount: false,
  showSessionPreview: false,
};

const defaultProps = {
  settings: defaultSettings,
  category: chatCategory,
  onSettingChange: vi.fn(),
  t,
};

const renderSettings = (overrides: Partial<typeof defaultProps> = {}) => {
  const props = { ...defaultProps, ...overrides };
  return { props, ...render(<ChatHistorySettings {...props} />) };
};

describe("ChatHistorySettings", () => {
  it("renders the session list section and its controls", () => {
    renderSettings();

    expect(screen.getByText("userSettings.groups.sessionList")).toBeInTheDocument();
    expect(
      screen.getByRole("checkbox", { name: /userSettings\.fields\.showSessionMessageCount/i }),
    ).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: /userSettings\.fields\.showSessionPreview/i })).toBeInTheDocument();
  });

  it("calls onSettingChange when session list display settings are toggled", async () => {
    const user = userEvent.setup();
    const onSettingChange = vi.fn();
    renderSettings({ onSettingChange });

    await user.click(screen.getByRole("checkbox", { name: /userSettings\.fields\.showSessionMessageCount/i }));
    await user.click(screen.getByRole("checkbox", { name: /userSettings\.fields\.showSessionPreview/i }));

    expect(onSettingChange).toHaveBeenNthCalledWith(1, "showSessionMessageCount", true);
    expect(onSettingChange).toHaveBeenNthCalledWith(2, "showSessionPreview", true);
  });

  it("offers to reset a changed session-list setting to its shipped default and hides it otherwise", () => {
    const onSettingChange = vi.fn();
    renderSettings({
      settings: { showSessionMessageCount: true, showSessionPreview: false },
      onSettingChange,
    });

    expect(screen.getAllByText("Default: Off")).toHaveLength(1);
    fireEvent.click(screen.getByRole("button", { name: "Reset to default" }));
    expect(onSettingChange).toHaveBeenCalledWith("showSessionMessageCount", false);
  });
});
