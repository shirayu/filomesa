import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { VisualCategory } from "@/constants/visual-categories";
import { USER_REASONING_EFFORT_VALUES } from "@/types/api/contracts.gen";
import { ReasoningEffortSettings, type ReasoningEffortSettingsValues } from "./ReasoningEffortSettings";

const t = (key: string) => key;

const chatCategory: VisualCategory = "chat";

const defaultSettings: ReasoningEffortSettingsValues = {
  reasoningEffortDefault: null,
};

const defaultProps = {
  settings: defaultSettings,
  category: chatCategory,
  onSettingChange: vi.fn(),
  t,
};

const renderSettings = (overrides: Partial<typeof defaultProps> = {}) => {
  const props = { ...defaultProps, ...overrides };
  return { props, ...render(<ReasoningEffortSettings {...props} />) };
};

describe("ReasoningEffortSettings", () => {
  it("renders the generated user reasoning effort values plus Default", () => {
    renderSettings();

    expect(
      screen.getByRole("radio", { name: "userSettings.fields.reasoningEffortDefaultOptions.default" }),
    ).toBeChecked();
    for (const value of USER_REASONING_EFFORT_VALUES) {
      expect(
        screen.getByRole("radio", { name: `userSettings.fields.reasoningEffortDefaultOptions.${value}` }),
      ).toBeInTheDocument();
    }
  });

  it.each(USER_REASONING_EFFORT_VALUES)("selects %s through the generated option", async (value) => {
    const user = userEvent.setup();
    const onSettingChange = vi.fn();
    renderSettings({ onSettingChange });

    await user.click(screen.getByRole("radio", { name: `userSettings.fields.reasoningEffortDefaultOptions.${value}` }));

    expect(onSettingChange).toHaveBeenCalledWith("reasoningEffortDefault", value);
  });

  it("sends null when Default clears the saved value", async () => {
    const user = userEvent.setup();
    const onSettingChange = vi.fn();
    renderSettings({
      settings: { reasoningEffortDefault: USER_REASONING_EFFORT_VALUES[0] },
      onSettingChange,
    });

    await user.click(screen.getByRole("radio", { name: "userSettings.fields.reasoningEffortDefaultOptions.default" }));

    expect(onSettingChange).toHaveBeenCalledWith("reasoningEffortDefault", null);
  });
});
