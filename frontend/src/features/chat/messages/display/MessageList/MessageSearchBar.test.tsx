import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { MessageSearchBar } from "./MessageSearchBar";

describe("MessageSearchBar", () => {
  it("clears the message query and returns focus to the search field", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(
      <MessageSearchBar
        isOpen
        queryState={{ value: "needle", onChange }}
        matchState={{ count: 1, activeIndex: 0 }}
        focusRequestKey={-1}
        onNext={vi.fn()}
        onPrevious={vi.fn()}
        onClose={vi.fn()}
      />,
    );

    const input = screen.getByTestId("message-search-input");
    await user.click(screen.getByRole("button", { name: "Clear search" }));

    expect(onChange).toHaveBeenCalledWith("");
    expect(input).toHaveFocus();
  });
});
