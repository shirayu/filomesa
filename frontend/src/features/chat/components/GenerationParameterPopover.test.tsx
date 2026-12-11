import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { ComposerParameterValue } from "../parameters/generation/generationParameterTypes";
import type { ConversationHistoryRange } from "./ConversationHistoryCountInput";
import { GenerationParameterPopover } from "./GenerationParameterPopover";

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

const customTopP: ComposerParameterValue = {
  key: "top_p",
  origin: "custom",
  value: 0.5,
  recommendedValue: 1,
};

const defaultHistoryRange: ConversationHistoryRange = {
  historyMessageCount: null,
  onHistoryMessageCountChange: vi.fn(),
};

const defaultProps = {
  parameters: [recommendedTemperature, customTopP],
  historyRange: defaultHistoryRange,
  onSetCustomValue: vi.fn(),
  onResetToRecommended: vi.fn(),
  pinning: {
    pinnedKeys: new Set<"temperature" | "top_p">(),
    onTogglePin: vi.fn(),
    isPinSaving: false,
  },
};

describe("GenerationParameterPopover", () => {
  it("renders the trigger at the same icon-lg size as other composer triggers", () => {
    render(<GenerationParameterPopover {...defaultProps} />);

    const trigger = screen.getByTestId("generation-parameter-popover-trigger");
    expect(trigger.className).toContain("size-10");
    expect(trigger.querySelector("svg")).toHaveClass("h-5", "w-5");
  });

  it("shows a badge with the active override count", () => {
    render(<GenerationParameterPopover {...defaultProps} />);

    const trigger = screen.getByTestId("generation-parameter-popover-trigger");
    expect(trigger).toHaveTextContent("1");
  });

  it("hides the badge when there are no active overrides", () => {
    render(<GenerationParameterPopover {...defaultProps} parameters={[recommendedTemperature]} />);

    const trigger = screen.getByTestId("generation-parameter-popover-trigger");
    expect(trigger).toHaveTextContent("");
  });

  it("counts a non-default conversation history selection as an active override", () => {
    render(
      <GenerationParameterPopover
        {...defaultProps}
        parameters={[recommendedTemperature]}
        historyRange={{ ...defaultProps.historyRange, historyMessageCount: 5 }}
      />,
    );

    expect(screen.getByTestId("generation-parameter-popover-trigger")).toHaveTextContent("1");
  });

  it("opens the popover content with a row per composer parameter on click", async () => {
    const user = userEvent.setup();
    render(<GenerationParameterPopover {...defaultProps} />);

    await user.click(screen.getByTestId("generation-parameter-popover-trigger"));

    expect(await screen.findByTestId("generation-parameter-row-temperature")).toBeInTheDocument();
    expect(screen.getByTestId("generation-parameter-row-top_p")).toBeInTheDocument();
    expect(screen.getByLabelText("chat.parameters.generation.historyRange")).toHaveValue(null);
    expect(screen.getByLabelText("chat.parameters.generation.historyRange")).toHaveAttribute(
      "placeholder",
      "chat.parameters.generation.historyAll",
    );
  });

  it("calls onTogglePin for the clicked row", async () => {
    const user = userEvent.setup();
    const onTogglePin = vi.fn();
    render(<GenerationParameterPopover {...defaultProps} pinning={{ ...defaultProps.pinning, onTogglePin }} />);

    await user.click(screen.getByTestId("generation-parameter-popover-trigger"));
    const row = await screen.findByTestId("generation-parameter-row-temperature");
    await user.click(
      screen.getByRole("button", { name: "chat.parameters.generation.pinFor:chat.parameters.temperature" }),
    );

    expect(onTogglePin).toHaveBeenCalledWith("temperature");
    expect(row).toBeInTheDocument();
  });
});
