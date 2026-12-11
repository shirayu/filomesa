import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { ComposerParameterValue } from "../parameters/generation/generationParameterTypes";
import type { ConversationHistoryRange } from "./ConversationHistoryCountInput";
import { PinnedParameterQuickControls } from "./PinnedParameterQuickControls";

vi.mock("react-i18next", () => ({
  useTranslation: () => ({
    t: (key: string, options?: { name?: string }) => (options?.name ? `${key}:${options.name}` : key),
  }),
}));

const temperature: ComposerParameterValue = {
  key: "temperature",
  origin: "recommended",
  value: 0.7,
  recommendedValue: 0.7,
};

const seed: ComposerParameterValue = {
  key: "seed",
  origin: "custom",
  value: 42,
  recommendedValue: undefined,
};

describe("PinnedParameterQuickControls", () => {
  it("renders nothing when no parameters are pinned", () => {
    const { container } = render(
      <PinnedParameterQuickControls
        pinnedKeys={[]}
        parameters={[temperature]}
        onSetCustomValue={vi.fn()}
        onResetToRecommended={vi.fn()}
      />,
    );

    expect(container).toBeEmptyDOMElement();
  });

  it("renders pinned parameters in pinned order with nowrap and horizontal scroll", () => {
    render(
      <PinnedParameterQuickControls
        pinnedKeys={["seed", "temperature"]}
        parameters={[temperature, seed]}
        onSetCustomValue={vi.fn()}
        onResetToRecommended={vi.fn()}
      />,
    );

    const row = screen.getByTestId("pinned-parameter-quick-controls");
    expect(row).toHaveClass("whitespace-nowrap", "overflow-x-auto");
    const controls = screen.getAllByTestId(/^pinned-parameter-(seed|temperature)$/);
    expect(controls.map((el) => el.getAttribute("data-testid"))).toEqual([
      "pinned-parameter-seed",
      "pinned-parameter-temperature",
    ]);
  });

  it("skips a pinned key that has no matching parameter view model", () => {
    render(
      <PinnedParameterQuickControls
        pinnedKeys={["top_p"]}
        parameters={[temperature]}
        onSetCustomValue={vi.fn()}
        onResetToRecommended={vi.fn()}
      />,
    );

    expect(screen.queryByTestId("pinned-parameter-top_p")).not.toBeInTheDocument();
  });

  it("calls onSetCustomValue with the parsed number when the input changes", () => {
    const onSetCustomValue = vi.fn();
    render(
      <PinnedParameterQuickControls
        pinnedKeys={["temperature"]}
        parameters={[temperature]}
        onSetCustomValue={onSetCustomValue}
        onResetToRecommended={vi.fn()}
      />,
    );

    const input = screen.getByLabelText("chat.parameters.temperature");
    fireEvent.change(input, { target: { value: "0.9" } });

    expect(onSetCustomValue).toHaveBeenLastCalledWith("temperature", 0.9);
  });

  it("does not pass an out-of-range value to the custom-value handler", () => {
    const onSetCustomValue = vi.fn();
    render(
      <PinnedParameterQuickControls
        pinnedKeys={["temperature"]}
        parameters={[temperature]}
        onSetCustomValue={onSetCustomValue}
        onResetToRecommended={vi.fn()}
      />,
    );

    fireEvent.change(screen.getByLabelText("chat.parameters.temperature"), { target: { value: "3" } });

    expect(onSetCustomValue).not.toHaveBeenCalled();
  });

  it("resets a pinned custom parameter to recommended and disables reset for recommended values", () => {
    const onResetToRecommended = vi.fn();
    render(
      <PinnedParameterQuickControls
        pinnedKeys={["seed", "temperature"]}
        parameters={[temperature, seed]}
        onSetCustomValue={vi.fn()}
        onResetToRecommended={onResetToRecommended}
      />,
    );

    const seedReset = screen.getByRole("button", {
      name: "chat.parameters.generation.resetToRecommendedFor:chat.parameters.seed",
    });
    const temperatureReset = screen.getByRole("button", {
      name: "chat.parameters.generation.resetToRecommendedFor:chat.parameters.temperature",
    });
    expect(seedReset).toBeEnabled();
    expect(temperatureReset).toBeDisabled();

    fireEvent.click(seedReset);
    expect(onResetToRecommended).toHaveBeenCalledWith("seed");
  });

  it("resets pinned conversation history to all and disables reset when already all", () => {
    const onHistoryMessageCountChange = vi.fn();
    const historyRange: ConversationHistoryRange = {
      historyMessageCount: 12,
      onHistoryMessageCountChange,
    };
    const { rerender } = render(
      <PinnedParameterQuickControls
        pinnedKeys={[]}
        parameters={[]}
        historyRangePinned
        historyRange={historyRange}
        onSetCustomValue={vi.fn()}
        onResetToRecommended={vi.fn()}
      />,
    );

    const reset = screen.getByRole("button", { name: "chat.parameters.generation.resetHistoryRange" });
    expect(reset).toBeEnabled();
    fireEvent.click(reset);
    expect(onHistoryMessageCountChange).toHaveBeenCalledWith(null);

    rerender(
      <PinnedParameterQuickControls
        pinnedKeys={[]}
        parameters={[]}
        historyRangePinned
        historyRange={{ ...historyRange, historyMessageCount: null }}
        onSetCustomValue={vi.fn()}
        onResetToRecommended={vi.fn()}
      />,
    );
    expect(screen.getByRole("button", { name: "chat.parameters.generation.resetHistoryRange" })).toBeDisabled();
  });
});
