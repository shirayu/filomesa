import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { JsonEditor } from "./json-editor";

vi.unmock("@/components/ui/json-editor-surface");
vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));

const Harness = ({ initial, isInvalid }: { initial: string; isInvalid?: boolean }) => {
  const [value, setValue] = useState(initial);
  return <JsonEditor value={value} onChange={setValue} ariaLabel="schema" isInvalid={isInvalid} describedBy="hint" />;
};

const findEditor = async () => {
  await vi.waitFor(() => expect(document.querySelector(".cm-content")).not.toBeNull());
  return screen.getByRole("textbox", { name: "schema" });
};

// jsdom has no layout; CodeMirror measures text ranges after edits.
Range.prototype.getClientRects = () => document.createElement("div").getClientRects();

describe("JsonEditor", () => {
  it("labels the editable CodeMirror content and reports invalidity on it", async () => {
    render(<Harness initial="{" isInvalid />);

    const editor = await findEditor();

    expect(editor).toHaveClass("cm-content");
    expect(editor).toHaveAttribute("aria-invalid", "true");
    expect(editor).toHaveAttribute("aria-describedby", "hint");
    expect(screen.getByRole("button", { name: "common.actions.formatJson" })).toBeDisabled();
  });

  it("reformats valid JSON only when asked", async () => {
    const user = userEvent.setup();
    render(<Harness initial='{"type":"object"}' />);
    const editor = await findEditor();
    const lines = () => Array.from(editor.querySelectorAll(".cm-line"), (line) => line.textContent);
    expect(lines()).toEqual(['{"type":"object"}']);

    await user.click(screen.getByRole("button", { name: "common.actions.formatJson" }));

    await vi.waitFor(() => expect(lines()).toEqual(["{", '  "type": "object"', "}"]));
  });

  it("shows the reformatted text at once when asked right after typing", async () => {
    const user = userEvent.setup();
    render(<Harness initial="" />);
    const editor = await findEditor();
    await user.type(editor, "[[1]");

    await user.click(screen.getByRole("button", { name: "common.actions.formatJson" }));

    // No waiting: a delayed replacement could overwrite text typed in the meantime.
    expect(Array.from(editor.querySelectorAll(".cm-line"), (line) => line.textContent)).toEqual(["[", "  1", "]"]);
  });

  it("lets Tab leave the editor", async () => {
    const user = userEvent.setup();
    render(<Harness initial='{"a":1}' />);
    const editor = await findEditor();
    editor.focus();

    await user.tab();

    expect(screen.getByRole("button", { name: "common.actions.formatJson" })).toHaveFocus();
  });
});
