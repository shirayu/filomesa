import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { TextAttachmentSyntaxCombobox } from "./TextAttachmentSyntaxCombobox";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

describe("TextAttachmentSyntaxCombobox", () => {
  it("shows the current value's label on the trigger", () => {
    render(<TextAttachmentSyntaxCombobox value="markdown" onValueChange={vi.fn()} />);

    expect(screen.getByRole("combobox", { name: "chat.attachment.editor.syntaxLabel" })).toHaveTextContent(
      "chat.attachment.editor.syntax.markdown",
    );
  });

  it("opens the option list and calls onValueChange when an option is selected", async () => {
    const user = userEvent.setup();
    const onValueChange = vi.fn();
    render(<TextAttachmentSyntaxCombobox value="plainText" onValueChange={onValueChange} />);

    await user.click(screen.getByRole("combobox", { name: "chat.attachment.editor.syntaxLabel" }));
    await user.click(screen.getByRole("option", { name: "chat.attachment.editor.syntax.python" }));

    expect(onValueChange).toHaveBeenCalledWith("python");
  });

  it("filters options by typed text matching the display label", async () => {
    const user = userEvent.setup();
    render(<TextAttachmentSyntaxCombobox value="plainText" onValueChange={vi.fn()} />);

    await user.click(screen.getByRole("combobox", { name: "chat.attachment.editor.syntaxLabel" }));
    await user.type(screen.getByPlaceholderText("chat.attachment.editor.syntaxSearchPlaceholder"), "python");

    expect(screen.getByRole("option", { name: "chat.attachment.editor.syntax.python" })).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "chat.attachment.editor.syntax.markdown" })).not.toBeInTheDocument();
  });

  it("clears the syntax search without closing the popover", async () => {
    const user = userEvent.setup();
    render(<TextAttachmentSyntaxCombobox value="plainText" onValueChange={vi.fn()} />);

    await user.click(screen.getByRole("combobox", { name: "chat.attachment.editor.syntaxLabel" }));
    const input = screen.getByPlaceholderText("chat.attachment.editor.syntaxSearchPlaceholder");
    await user.type(input, "zzzznonexistent");
    await user.click(screen.getByRole("button", { name: "common.actions.clearSearch" }));

    expect(input).toHaveValue("");
    expect(screen.getByRole("option", { name: "chat.attachment.editor.syntax.markdown" })).toBeInTheDocument();
  });

  it("filters options by search alias (e.g. 'md' surfaces Markdown)", async () => {
    const user = userEvent.setup();
    render(<TextAttachmentSyntaxCombobox value="plainText" onValueChange={vi.fn()} />);

    await user.click(screen.getByRole("combobox", { name: "chat.attachment.editor.syntaxLabel" }));
    await user.type(screen.getByPlaceholderText("chat.attachment.editor.syntaxSearchPlaceholder"), "md");

    expect(screen.getByRole("option", { name: "chat.attachment.editor.syntax.markdown" })).toBeInTheDocument();
  });

  it("filters options by search alias (e.g. 'ts' surfaces TypeScript)", async () => {
    const user = userEvent.setup();
    render(<TextAttachmentSyntaxCombobox value="plainText" onValueChange={vi.fn()} />);

    await user.click(screen.getByRole("combobox", { name: "chat.attachment.editor.syntaxLabel" }));
    await user.type(screen.getByPlaceholderText("chat.attachment.editor.syntaxSearchPlaceholder"), "ts");

    expect(screen.getByRole("option", { name: "chat.attachment.editor.syntax.typescript" })).toBeInTheDocument();
  });

  it("shows a no-results message when nothing matches", async () => {
    const user = userEvent.setup();
    render(<TextAttachmentSyntaxCombobox value="plainText" onValueChange={vi.fn()} />);

    await user.click(screen.getByRole("combobox", { name: "chat.attachment.editor.syntaxLabel" }));
    await user.type(screen.getByPlaceholderText("chat.attachment.editor.syntaxSearchPlaceholder"), "zzzznonexistent");

    expect(screen.getByText("chat.attachment.editor.syntaxNoResults")).toBeInTheDocument();
  });
});
