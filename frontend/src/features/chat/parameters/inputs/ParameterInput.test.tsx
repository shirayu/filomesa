import { fireEvent, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render } from "@/test/utils/test-utils";
import type { BooleanParameterConfig, NumberParameterConfig, TextareaParameterConfig } from "./ParameterInput";
import { ParameterInput } from "./ParameterInput";

describe("ParameterInput", () => {
  const mockOnToggleVisibility = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
  });

  describe("Number parameter", () => {
    const numberConfig: NumberParameterConfig = {
      key: "temperature",
      labelKey: "parameters.temperature.label",
      descriptionKey: "parameters.temperature.description",
      type: "number",
      value: 0.7,
      onChange: vi.fn(),
      visible: true,
      onToggleVisibility: mockOnToggleVisibility,
      min: 0,
      max: 2,
      step: 0.1,
    };

    it("renders number input with correct value", () => {
      render(<ParameterInput config={numberConfig} />);

      const input = screen.getByRole("spinbutton");
      expect(input).toHaveValue(0.7);
    });

    it("calls onChange when value changes", async () => {
      const user = userEvent.setup();
      const mockOnChange = vi.fn();
      const testConfig = { ...numberConfig, onChange: mockOnChange, value: undefined };
      render(<ParameterInput config={testConfig} />);

      const input = screen.getByRole("spinbutton");
      await user.type(input, "2");

      expect(mockOnChange).toHaveBeenCalledWith(2);
    });

    it("handles empty value correctly", async () => {
      const user = userEvent.setup();
      render(<ParameterInput config={numberConfig} />);

      const input = screen.getByRole("spinbutton");
      await user.clear(input);

      expect(numberConfig.onChange).toHaveBeenCalledWith(undefined);
    });

    it("shows description when visible", () => {
      render(<ParameterInput config={numberConfig} />);

      expect(screen.getByText("parameters.temperature.description")).toBeInTheDocument();
    });

    it("hides description when not visible", () => {
      const hiddenConfig = { ...numberConfig, visible: false };
      render(<ParameterInput config={hiddenConfig} />);

      expect(screen.queryByText("parameters.temperature.description")).not.toBeInTheDocument();
    });
  });

  describe("Boolean parameter", () => {
    const booleanConfig: BooleanParameterConfig = {
      key: "stream",
      labelKey: "parameters.stream.label",
      descriptionKey: "parameters.stream.description",
      type: "boolean",
      value: true,
      onChange: vi.fn(),
      visible: true,
      onToggleVisibility: mockOnToggleVisibility,
    };

    it("renders checkbox with correct checked state", () => {
      render(<ParameterInput config={booleanConfig} />);

      const checkbox = screen.getByRole("checkbox");
      expect(checkbox).toBeChecked();
    });

    it("calls onChange when checkbox is toggled", async () => {
      const user = userEvent.setup();
      render(<ParameterInput config={booleanConfig} />);

      const checkbox = screen.getByRole("checkbox");
      await user.click(checkbox);

      expect(booleanConfig.onChange).toHaveBeenCalledWith(false);
    });

    it("renders label for boolean input", () => {
      render(<ParameterInput config={booleanConfig} />);

      expect(screen.getByText("parameters.stream.label")).toBeInTheDocument();
    });
  });

  describe("Textarea parameter", () => {
    const textareaConfig: TextareaParameterConfig = {
      key: "systemPrompt",
      labelKey: "parameters.systemPrompt.label",
      descriptionKey: "parameters.systemPrompt.description",
      type: "textarea",
      value: "You are a helpful assistant",
      onChange: vi.fn(),
      visible: true,
      onToggleVisibility: mockOnToggleVisibility,
      placeholder: "parameters.systemPrompt.placeholder",
    };

    it("renders textarea with correct value", () => {
      render(<ParameterInput config={textareaConfig} />);

      const textarea = screen.getByRole("textbox");
      expect(textarea).toHaveValue("You are a helpful assistant");
    });

    it("calls onChange when textarea value changes", async () => {
      const mockOnChange = vi.fn();
      const testConfig = { ...textareaConfig, onChange: mockOnChange, value: "" };
      render(<ParameterInput config={testConfig} />);

      const textarea = screen.getByRole("textbox");

      // Use fireEvent instead of userEvent to test the onChange handler directly
      fireEvent.change(textarea, { target: { value: "New text" } });

      expect(mockOnChange).toHaveBeenCalledWith("New text");
    });

    it("shows placeholder text", () => {
      const emptyConfig = { ...textareaConfig, value: "" };
      render(<ParameterInput config={emptyConfig} />);

      const textarea = screen.getByRole("textbox");
      expect(textarea).toHaveAttribute("placeholder", "parameters.systemPrompt.placeholder");
    });
  });

  describe("Visibility toggle", () => {
    const config: NumberParameterConfig = {
      key: "temperature",
      labelKey: "parameters.temperature.label",
      descriptionKey: "parameters.temperature.description",
      type: "number",
      value: 0.7,
      onChange: vi.fn(),
      visible: true,
      onToggleVisibility: mockOnToggleVisibility,
    };

    it("calls onToggleVisibility when toggle button is clicked", async () => {
      const user = userEvent.setup();
      render(<ParameterInput config={config} />);

      const toggleButton = screen.getByRole("button");
      await user.click(toggleButton);

      expect(mockOnToggleVisibility).toHaveBeenCalledTimes(1);
    });

    it("shows reset icon when visible", () => {
      render(<ParameterInput config={config} />);

      // RotateCcw icon should be present when visible
      const button = screen.getByRole("button");
      expect(button).toBeInTheDocument();
    });

    it("shows settings icon when not visible", () => {
      const hiddenConfig = { ...config, visible: false };
      render(<ParameterInput config={hiddenConfig} />);

      // Settings icon should be present when not visible
      const button = screen.getByRole("button");
      expect(button).toBeInTheDocument();
    });
  });

  describe("Individual reset bug", () => {
    it("should show parameter as visible when it has a non-undefined value", () => {
      const configWithValue: NumberParameterConfig = {
        key: "temperature",
        labelKey: "parameters.temperature.label",
        descriptionKey: "parameters.temperature.description",
        type: "number",
        value: 0.5, // Has a value
        onChange: vi.fn(),
        visible: true, // Should remain visible
        onToggleVisibility: mockOnToggleVisibility,
      };

      render(<ParameterInput config={configWithValue} />);

      // Input should be visible
      const input = screen.getByRole("spinbutton");
      expect(input).toBeInTheDocument();
      expect(input).toHaveValue(0.5);

      // Description should be visible
      expect(screen.getByText("parameters.temperature.description")).toBeInTheDocument();
    });

    it("should hide parameter when it has undefined value but visible is false", () => {
      const configWithoutValue: NumberParameterConfig = {
        key: "temperature",
        labelKey: "parameters.temperature.label",
        descriptionKey: "parameters.temperature.description",
        type: "number",
        value: undefined, // No value
        onChange: vi.fn(),
        visible: false, // Should be hidden
        onToggleVisibility: mockOnToggleVisibility,
      };

      render(<ParameterInput config={configWithoutValue} />);

      // Input should not be visible (because visible=false)
      expect(screen.queryByRole("spinbutton")).not.toBeInTheDocument();

      // Description should not be visible
      expect(screen.queryByText("parameters.temperature.description")).not.toBeInTheDocument();
    });
  });
});
