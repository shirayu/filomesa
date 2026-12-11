import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ConversationHistoryCountInput } from "./ConversationHistoryCountInput";

const renderInput = (historyMessageCount: number | null = 15) => {
  const range = {
    historyMessageCount,
    onHistoryMessageCountChange: vi.fn(),
  };
  render(<ConversationHistoryCountInput range={range} id="history" className="" />);
  return { range, input: screen.getByRole<HTMLInputElement>("spinbutton") };
};

describe("ConversationHistoryCountInput", () => {
  it("does not switch to all while the field is transiently cleared", () => {
    const { range, input } = renderInput();

    fireEvent.change(input, { target: { value: "" } });

    expect(range.onHistoryMessageCountChange).not.toHaveBeenCalled();
    expect(input.value).toBe("");
  });

  it("commits all when the cleared field loses focus", () => {
    const { range, input } = renderInput();

    fireEvent.change(input, { target: { value: "" } });
    fireEvent.blur(input);

    expect(range.onHistoryMessageCountChange).toHaveBeenCalledWith(null);
  });

  it("commits last_n for a typed count after clearing", () => {
    const { range, input } = renderInput();

    fireEvent.change(input, { target: { value: "" } });
    fireEvent.change(input, { target: { value: "5" } });
    fireEvent.blur(input);

    expect(range.onHistoryMessageCountChange).toHaveBeenCalledWith(5);
  });

  it("stores zero directly for current-only history", () => {
    const { range, input } = renderInput();

    fireEvent.change(input, { target: { value: "0" } });

    expect(range.onHistoryMessageCountChange).toHaveBeenCalledWith(0);
  });

  it("exposes the range hint through aria-describedby", () => {
    const { input } = renderInput();

    const hint = document.getElementById(input.getAttribute("aria-describedby") ?? "");
    expect(hint?.textContent).toContain("Leave blank for all history");
  });
});
