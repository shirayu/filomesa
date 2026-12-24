import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ReasoningEffortSelector } from "./ReasoningEffortSelector";

vi.mock("react-i18next", () => ({
  useTranslation: () => ({
    t: (key: string, options?: { effort?: string }) => (options?.effort ? `${key}:${options.effort}` : key),
  }),
}));

const defaultProps = {
  value: "high" as const,
  defaultValue: "low" as const,
  support: "supported" as const,
  selectedModel: "model-a",
  onChange: vi.fn(),
};

describe("ReasoningEffortSelector", () => {
  it("uses a meter trigger and explains the active override on hover", async () => {
    const user = userEvent.setup();
    render(<ReasoningEffortSelector {...defaultProps} />);

    const meter = screen.getByTestId("reasoning-effort-meter");
    expect(screen.getByTestId("reasoning-effort-hover-target")).toHaveClass("hover:bg-accent/70");
    const segments = screen.getAllByTestId("reasoning-effort-meter-segment");
    expect(meter).toHaveClass("grid", "grid-cols-3", "grid-rows-2");
    expect(segments).toHaveLength(6);
    expect(segments.filter((segment) => segment.getAttribute("data-filled") === "true")).toHaveLength(4);
    expect(screen.getByRole("combobox")).toHaveClass("border-0", "focus-visible:ring-0", "focus-visible:ring-offset-0");
    expect(segments[0]).not.toHaveClass("group-hover:bg-primary/70");
    expect(screen.getByRole("combobox")).toHaveTextContent(/^$/);

    await user.hover(screen.getByTestId("reasoning-effort-hover-target"));

    expect(
      await screen.findByText("chat.models.reasoningEffort.tooltip.override:chat.models.reasoningEffort.high"),
    ).toBeInTheDocument();
  });

  it("saves the selected effort as the default from the chat control", async () => {
    const user = userEvent.setup();
    const onSetDefault = vi.fn().mockResolvedValue(undefined);
    render(<ReasoningEffortSelector {...defaultProps} onSetDefault={onSetDefault} />);

    expect(screen.queryByTestId("reasoning-effort-set-default")).not.toBeInTheDocument();
    await user.click(screen.getByRole("combobox"));
    expect(screen.getByTestId("reasoning-effort-set-default")).toBeInTheDocument();
    await user.click(screen.getByTestId("reasoning-effort-set-default"));

    expect(onSetDefault).toHaveBeenCalledWith("high");
  });

  it("shows only user efforts declared by the selected model", async () => {
    const user = userEvent.setup();
    render(<ReasoningEffortSelector {...defaultProps} reasoningEfforts={["low", "minimal", "xhigh"]} />);

    await user.click(screen.getByRole("combobox"));

    expect(screen.getByRole("option", { name: "chat.models.reasoningEffort.low" })).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "chat.models.reasoningEffort.medium" })).not.toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "chat.models.reasoningEffort.max" })).not.toBeInTheDocument();
  });

  it("keeps only the provider default option for an explicitly empty effort list", async () => {
    const user = userEvent.setup();
    render(<ReasoningEffortSelector {...defaultProps} value={null} reasoningEfforts={[]} />);

    await user.click(screen.getByRole("combobox"));

    expect(screen.getAllByRole("option")).toHaveLength(1);
    expect(screen.getByRole("option")).toHaveTextContent("chat.models.reasoningEffort.defaultOption");
  });

  it("marks an unsupported override and lets the user return to provider default", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<ReasoningEffortSelector {...defaultProps} reasoningEfforts={["low"]} onChange={onChange} />);

    await user.click(screen.getByRole("combobox"));

    expect(
      screen.getByRole("option", {
        name: "chat.models.reasoningEffort.unsupportedOption:chat.models.reasoningEffort.high",
      }),
    ).toHaveAttribute("aria-disabled", "true");
    await user.click(screen.getByRole("option", { name: /chat.models.reasoningEffort.defaultOption/ }));

    expect(onChange).toHaveBeenCalledWith(null);
  });

  it("explains an unsupported saved default without replacing it", async () => {
    const user = userEvent.setup();
    render(<ReasoningEffortSelector {...defaultProps} value={null} defaultValue="high" reasoningEfforts={["low"]} />);

    await user.hover(screen.getByTestId("reasoning-effort-hover-target"));

    expect(
      await screen.findByText(
        "chat.models.reasoningEffort.tooltip.defaultUnsupported:chat.models.reasoningEffort.high",
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole("combobox")).toHaveAttribute("aria-describedby", "reasoning-effort-help");
    expect(document.getElementById("reasoning-effort-help")).toHaveClass("sr-only");
  });
});
