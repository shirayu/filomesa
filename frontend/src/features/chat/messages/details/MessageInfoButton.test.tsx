import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { MessageInfoButton } from "./MessageInfoButton";

describe("MessageInfoButton", () => {
  it("renders the info button with an svg icon", () => {
    render(
      <MessageInfoButton>
        <span>tooltip content</span>
      </MessageInfoButton>,
    );

    expect(screen.getByRole("button")).toBeInTheDocument();
    expect(document.querySelector("svg")).toBeInTheDocument();
  });

  it("opens diagnostic content from an explicit keyboard-accessible trigger", async () => {
    const user = userEvent.setup();
    render(
      <MessageInfoButton>
        <span>diagnostic content</span>
      </MessageInfoButton>,
    );

    const trigger = screen.getByRole("button");
    await user.tab();
    expect(trigger).toHaveFocus();
    await user.keyboard("{Enter}");

    expect(screen.getByText("diagnostic content")).toBeInTheDocument();
  });
});
