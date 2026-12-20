import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Popover } from "@/components/ui/popover";
import type { ComposerParameterValue } from "../parameters/generation/generationParameterTypes";
import type { ConversationHistoryRange } from "./ConversationHistoryCountInput";
import {
  GenerationParameterPopoverContent,
  type GenerationParameterPopoverContentProps,
} from "./GenerationParameterPopoverContent";

const renderContent = (props: GenerationParameterPopoverContentProps) =>
  render(
    <Popover open>
      <GenerationParameterPopoverContent {...props} />
    </Popover>,
  );

vi.mock("react-i18next", () => ({
  useTranslation: () => ({
    t: (key: string, options?: { name?: string }) => (options?.name ? `${key}:${options.name}` : key),
  }),
}));

const recommendedTemperature: ComposerParameterValue = {
  key: "temperature",
  origin: "recommended",
  value: 0.7,
  recommendedValue: 0.7,
};

const unsetSeed: ComposerParameterValue = {
  key: "seed",
  origin: "recommended",
  value: undefined,
  recommendedValue: undefined,
};

const defaultHistoryRange: ConversationHistoryRange = {
  historyMessageCount: null,
  onHistoryMessageCountChange: vi.fn(),
};

const defaultProps = {
  parameters: [recommendedTemperature, unsetSeed],
  historyRange: defaultHistoryRange,
  onSetCustomValue: vi.fn(),
  onResetToRecommended: vi.fn(),
  pinning: {
    pinnedKeys: new Set<"temperature">(["temperature"]),
    onTogglePin: vi.fn(),
    isPinSaving: false,
  },
};

describe("GenerationParameterPopoverContent", () => {
  it("shows the parameter value and pin state per row", () => {
    renderContent(defaultProps);

    expect(screen.getByLabelText("chat.parameters.temperature")).toHaveValue(0.7);
    expect(
      screen.getByRole("button", { name: "chat.parameters.generation.unpinFor:chat.parameters.temperature" }),
    ).toBeInTheDocument();
  });

  it("uses the Random placeholder for an unset seed and disables reset when already recommended", () => {
    renderContent(defaultProps);

    const seedRow = screen.getByTestId("generation-parameter-row-seed");
    expect(seedRow.querySelector("input")).toHaveAttribute(
      "placeholder",
      "chat.parameters.generation.seedRandomPlaceholder",
    );
    expect(
      screen.getByRole("button", {
        name: "chat.parameters.generation.resetToRecommendedFor:chat.parameters.temperature",
      }),
    ).toBeDisabled();
  });

  it("does not pass an out-of-range value to the custom-value handler", () => {
    const onSetCustomValue = vi.fn();
    renderContent({ ...defaultProps, onSetCustomValue });

    fireEvent.change(screen.getAllByRole("spinbutton")[0], { target: { value: "3" } });

    expect(onSetCustomValue).not.toHaveBeenCalled();
  });

  it("disables all pin buttons while a pin mutation is saving", () => {
    renderContent({ ...defaultProps, pinning: { ...defaultProps.pinning, isPinSaving: true } });

    expect(
      screen.getByRole("button", { name: "chat.parameters.generation.unpinFor:chat.parameters.temperature" }),
    ).toBeDisabled();
  });

  it("shows the schema input with an alert only for an invalid JSON Schema selection", () => {
    const setMode = vi.fn();
    renderContent({
      ...defaultProps,
      structuredOutput: {
        draft: { mode: "json_schema", schemaText: "{oops" },
        resolution: { status: "invalid", reason: "schemaNotJson" },
        isActive: true,
        setMode,
        setSchemaText: vi.fn(),
      },
    });

    expect(screen.getByLabelText("chat.parameters.generation.structuredOutput.schemaLabel")).toHaveAttribute(
      "aria-invalid",
      "true",
    );
    expect(screen.getByRole("alert")).toHaveTextContent(
      "chat.parameters.generation.structuredOutput.invalid.schemaNotJson",
    );

    fireEvent.click(screen.getByLabelText("chat.parameters.generation.structuredOutput.mode.jsonObject"));
    expect(setMode).toHaveBeenCalledWith("json_object");
  });

  it("hides the schema input for Default", () => {
    renderContent({
      ...defaultProps,
      structuredOutput: {
        draft: { mode: "default", schemaText: "" },
        resolution: { status: "ok", responseFormat: null },
        isActive: false,
        setMode: vi.fn(),
        setSchemaText: vi.fn(),
      },
    });

    expect(screen.queryByLabelText("chat.parameters.generation.structuredOutput.schemaLabel")).not.toBeInTheDocument();
  });
});
