import { describe, expect, it } from "vitest";
import { render, screen } from "@/test/utils/test-utils";
import { Textarea } from "./textarea";

describe("Textarea", () => {
  it("generates id and name when neither is provided", () => {
    render(<Textarea defaultValue="" />);

    const textarea = screen.getByRole("textbox");

    expect(textarea).toHaveAttribute("id");
    expect(textarea).toHaveAttribute("name", textarea.getAttribute("id"));
  });

  it("preserves explicit id and name", () => {
    render(<Textarea id="memo" name="model_memo" defaultValue="" />);

    const textarea = screen.getByRole("textbox");

    expect(textarea).toHaveAttribute("id", "memo");
    expect(textarea).toHaveAttribute("name", "model_memo");
  });
});
