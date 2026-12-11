import { fireEvent, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { render } from "@/test/utils/test-utils";
import { DefaultValueHint } from "./default-value-hint";

describe("DefaultValueHint", () => {
  it("offers a reset for a blank input even when the shipped default is 0", () => {
    const onReset = vi.fn();
    render(<DefaultValueHint defaultValue={0} currentValue="" onReset={onReset} />);

    fireEvent.click(screen.getByRole("button", { name: "Reset to default" }));

    expect(onReset).toHaveBeenCalledOnce();
  });

  it("renders nothing when the current value equals a numeric default", () => {
    render(<DefaultValueHint defaultValue={30} currentValue="30" onReset={vi.fn()} />);

    expect(screen.queryByText("Default: 30")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Reset to default" })).not.toBeInTheDocument();
  });

  it("compares string defaults exactly and shows them verbatim", () => {
    render(<DefaultValueHint defaultValue="alpha" currentValue="beta" onReset={vi.fn()} />);

    expect(screen.getByText("Default: alpha")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reset to default" })).toBeInTheDocument();
  });

  it("offers no reset while the current value has not loaded", () => {
    render(<DefaultValueHint defaultValue={30} currentValue={undefined} onReset={vi.fn()} />);

    expect(screen.queryByRole("button", { name: "Reset to default" })).not.toBeInTheDocument();
  });

  it("offers a reset for a cleared (null) input even when the shipped default is 0", () => {
    render(<DefaultValueHint defaultValue={0} currentValue={null} onReset={vi.fn()} />);

    expect(screen.getByRole("button", { name: "Reset to default" })).toBeInTheDocument();
  });

  it("offers a reset for a whitespace-only input even when the shipped default is 0", () => {
    render(<DefaultValueHint defaultValue={0} currentValue="  " onReset={vi.fn()} />);

    expect(screen.getByRole("button", { name: "Reset to default" })).toBeInTheDocument();
  });

  it("shows a long default in full", () => {
    const longDefault = `${"word ".repeat(20)}end`;
    render(<DefaultValueHint defaultValue={longDefault} currentValue="other" onReset={vi.fn()} />);

    expect(screen.getByText(`Default: ${longDefault}`)).toBeInTheDocument();
  });

  it("shows a boolean default as On or Off and resets only when the value differs", () => {
    const onReset = vi.fn();
    const { rerender } = render(<DefaultValueHint defaultValue={true} currentValue={false} onReset={onReset} />);

    expect(screen.getByText("Default: On")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Reset to default" }));
    expect(onReset).toHaveBeenCalledOnce();

    rerender(<DefaultValueHint defaultValue={true} currentValue={true} onReset={onReset} />);
    expect(screen.queryByText("Default: On")).not.toBeInTheDocument();
  });
});
