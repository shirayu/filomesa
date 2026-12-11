import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { VisualCategory } from "@/constants/visual-categories";
import { TitleGenerationSettings, type TitleGenerationSettingsValues } from "./TitleGenerationSettings";

const t = (key: string) => key;

const chatCategory: VisualCategory = "chat";

const defaultSettings: TitleGenerationSettingsValues = {
  autoTitleEnabled: false,
  titleGenerationMediaEnabled: false,
  autoTitlePrompt: "",
  autoMultipleTitlePrompt: "",
  autoMultipleTitleMaxTokens: 100,
  contextMaxChars: 3000,
};

const defaultProps = {
  settings: defaultSettings,
  validationErrors: {},
  category: chatCategory,
  onSettingChange: vi.fn(),
  onRequestSettingChange: { mediaEnabled: vi.fn(), contextMaxChars: vi.fn() },
  t,
};

const renderSettings = (overrides: Partial<typeof defaultProps> = {}) => {
  const props = { ...defaultProps, ...overrides };
  return { props, ...render(<TitleGenerationSettings {...props} />) };
};

describe("TitleGenerationSettings", () => {
  it("renders section heading", () => {
    renderSettings();
    expect(screen.getByText("userSettings.groups.titleGeneration")).toBeInTheDocument();
  });

  it("reflects autoTitleEnabled state in checkbox", () => {
    renderSettings({ settings: { ...defaultSettings, autoTitleEnabled: false } });
    expect(screen.getByLabelText("userSettings.fields.autoTitleGenerationEnabled")).not.toBeChecked();
  });

  it("calls onSettingChange when checkbox is toggled", async () => {
    const user = userEvent.setup();
    const onSettingChange = vi.fn();
    renderSettings({ settings: { ...defaultSettings, autoTitleEnabled: false }, onSettingChange });
    await user.click(screen.getByLabelText("userSettings.fields.autoTitleGenerationEnabled"));
    expect(onSettingChange).toHaveBeenCalledWith("autoTitleEnabled", true);
  });

  it("keeps prompt fields editable when autoTitleEnabled is false", () => {
    renderSettings({ settings: { ...defaultSettings, autoTitleEnabled: false } });
    expect(screen.getByLabelText("userSettings.fields.autoTitleGenerationPrompt")).toBeInTheDocument();
    expect(screen.getByLabelText("userSettings.fields.autoMultipleTitleGenerationPrompt")).toBeInTheDocument();
  });

  it("shows prompt fields when autoTitleEnabled is true", () => {
    renderSettings({ settings: { ...defaultSettings, autoTitleEnabled: true } });
    expect(screen.getByLabelText("userSettings.fields.autoTitleGenerationPrompt")).toBeInTheDocument();
    expect(screen.getByLabelText("userSettings.fields.autoMultipleTitleGenerationPrompt")).toBeInTheDocument();
  });

  it("calls onSettingChange when prompt textarea changes", async () => {
    const user = userEvent.setup();
    const onSettingChange = vi.fn();
    renderSettings({ settings: { ...defaultSettings, autoTitleEnabled: true }, onSettingChange });
    const textarea = screen.getByLabelText("userSettings.fields.autoTitleGenerationPrompt");
    await user.type(textarea, "new prompt");
    expect(onSettingChange).toHaveBeenCalledWith("autoTitlePrompt", expect.any(String));
  });

  it("calls onSettingChange when multi-title prompt textarea changes", async () => {
    const user = userEvent.setup();
    const onSettingChange = vi.fn();
    renderSettings({ settings: { ...defaultSettings, autoTitleEnabled: true }, onSettingChange });
    const textarea = screen.getByLabelText("userSettings.fields.autoMultipleTitleGenerationPrompt");
    await user.type(textarea, "multi prompt");
    expect(onSettingChange).toHaveBeenCalledWith("autoMultipleTitlePrompt", expect.any(String));
  });

  it("calls onSettingChange when max tokens input changes", () => {
    const onSettingChange = vi.fn();
    renderSettings({ settings: { ...defaultSettings, autoTitleEnabled: true }, onSettingChange });
    fireEvent.change(screen.getByLabelText("userSettings.fields.autoMultipleTitleGenerationMaxTokens"), {
      target: { value: "200" },
    });
    expect(onSettingChange).toHaveBeenCalledWith("autoMultipleTitleMaxTokens", 200);
  });

  it("shows validation error when provided", () => {
    renderSettings({
      settings: { ...defaultSettings, autoTitleEnabled: true },
      validationErrors: { "title_generation.auto_multiple_title_generation_max_tokens": "Must be positive" },
    });
    expect(screen.getByText("Must be positive")).toBeInTheDocument();
    expect(screen.getByLabelText("userSettings.fields.autoMultipleTitleGenerationMaxTokens")).toHaveClass(
      "border-destructive",
    );
  });

  it("uses generated range constraints and displays the context explanation", () => {
    renderSettings();
    const input = screen.getByLabelText("userSettings.fields.titleGenerationContextMaxChars");
    expect(input).toHaveAttribute("min", "1000");
    expect(input).toHaveAttribute("max", "12000");
    expect(input).toHaveValue(3000);
    expect(screen.getByText("userSettings.fields.titleGenerationContextMaxCharsHelp")).toBeInTheDocument();
  });

  it("calls onSettingChange when the context limit changes", () => {
    const onContextMaxCharsChange = vi.fn();
    renderSettings({ onRequestSettingChange: { mediaEnabled: vi.fn(), contextMaxChars: onContextMaxCharsChange } });
    fireEvent.change(screen.getByLabelText("userSettings.fields.titleGenerationContextMaxChars"), {
      target: { value: "4500" },
    });
    expect(onContextMaxCharsChange).toHaveBeenCalledWith(4500);
  });

  it("does not show validation error when errors object is empty", () => {
    renderSettings({ settings: { ...defaultSettings, autoTitleEnabled: true }, validationErrors: {} });
    expect(screen.queryByText("Must be positive")).not.toBeInTheDocument();
  });

  it("offers the shipped context limit as a reset only when the value differs", () => {
    const onContextMaxChars = vi.fn();
    const onRequestSettingChange = { mediaEnabled: vi.fn(), contextMaxChars: onContextMaxChars };
    const { rerender, props } = renderSettings({
      settings: { ...defaultSettings, contextMaxChars: 500 },
      onRequestSettingChange,
    });

    expect(screen.getByText("Default: 3000")).toBeInTheDocument();
    const hint = screen.getByText("Default: 3000").parentElement ?? document.body;
    fireEvent.click(within(hint).getByRole("button", { name: "Reset to default" }));
    expect(onContextMaxChars).toHaveBeenCalledWith(3000);

    rerender(<TitleGenerationSettings {...props} settings={{ ...defaultSettings, contextMaxChars: 3000 }} />);
    expect(screen.queryByText("Default: 3000")).not.toBeInTheDocument();
  });

  it("resets the multiple-title prompt to the shipped prompt and shows it in full", () => {
    const onSettingChange = vi.fn();
    renderSettings({
      settings: { ...defaultSettings, autoMultipleTitlePrompt: "custom prompt" },
      onSettingChange,
    });

    expect(
      screen.getByText(
        "Default: Generate 5 different concise titles for this conversation in English. Return only the titles, one per line, without quotes, numbering, or extra formatting.",
      ),
    ).toBeInTheDocument();
    const hint =
      screen.getByText(
        "Default: Generate 5 different concise titles for this conversation in English. Return only the titles, one per line, without quotes, numbering, or extra formatting.",
      ).parentElement ?? document.body;
    fireEvent.click(within(hint).getByRole("button", { name: "Reset to default" }));
    expect(onSettingChange).toHaveBeenCalledWith(
      "autoMultipleTitlePrompt",
      "Generate 5 different concise titles for this conversation in English. Return only the titles, one per line, without quotes, numbering, or extra formatting.",
    );
  });
});
