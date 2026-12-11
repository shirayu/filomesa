import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactElement } from "react";
import { describe, expect, it, vi } from "vitest";
import { Sheet, SheetContent } from "@/components/ui/sheet";
import { TextAttachmentEditorHeader } from "./TextAttachmentEditorHeader";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

// Sheet layout still uses SheetHeader/SheetTitle, which require a Dialog.Root
// ancestor.
const renderInSheet = (ui: ReactElement) =>
  render(
    <Sheet open>
      <SheetContent>{ui}</SheetContent>
    </Sheet>,
  );

const TestTextAttachmentEditorHeader = (props: {
  filename: string;
  onFilenameChange: (value: string) => void;
  sizeBytesSource: string;
  syntax: React.ComponentProps<typeof TextAttachmentEditorHeader>["value"]["syntax"];
  onSyntaxChange: React.ComponentProps<typeof TextAttachmentEditorHeader>["actions"]["onSyntaxChange"];
  isExpanded: boolean;
  onToggleExpanded: () => void;
  showExpandToggle?: boolean;
  layout?: "sheet" | "inline";
}) => (
  <TextAttachmentEditorHeader
    value={{ filename: props.filename, sizeBytesSource: props.sizeBytesSource, syntax: props.syntax }}
    actions={{
      onFilenameChange: props.onFilenameChange,
      onSyntaxChange: props.onSyntaxChange,
      onToggleExpanded: props.onToggleExpanded,
    }}
    view={{
      isExpanded: props.isExpanded,
      showExpandToggle: props.showExpandToggle,
      layout: props.layout,
    }}
  />
);

describe("TextAttachmentEditorHeader", () => {
  it("renders the filename in an editable input", () => {
    renderInSheet(
      <TestTextAttachmentEditorHeader
        filename="notes.md"
        onFilenameChange={vi.fn()}
        sizeBytesSource="hello"
        syntax="markdown"
        onSyntaxChange={vi.fn()}
        isExpanded={false}
        onToggleExpanded={vi.fn()}
      />,
    );

    expect(screen.getByLabelText("chat.attachment.editor.filenameLabel")).toHaveValue("notes.md");
  });

  it("calls onFilenameChange as the user types", async () => {
    const user = userEvent.setup();
    const onFilenameChange = vi.fn();
    renderInSheet(
      <TestTextAttachmentEditorHeader
        filename="notes.md"
        onFilenameChange={onFilenameChange}
        sizeBytesSource="hello"
        syntax="markdown"
        onSyntaxChange={vi.fn()}
        isExpanded={false}
        onToggleExpanded={vi.fn()}
      />,
    );

    await user.type(screen.getByLabelText("chat.attachment.editor.filenameLabel"), "!");

    expect(onFilenameChange).toHaveBeenCalled();
  });

  it("shows an Expand button when not expanded, and calls onToggleExpanded when clicked", async () => {
    const user = userEvent.setup();
    const onToggleExpanded = vi.fn();
    renderInSheet(
      <TestTextAttachmentEditorHeader
        filename="notes.md"
        onFilenameChange={vi.fn()}
        sizeBytesSource="hello"
        syntax="markdown"
        onSyntaxChange={vi.fn()}
        isExpanded={false}
        onToggleExpanded={onToggleExpanded}
      />,
    );

    const button = screen.getByRole("button", { name: "chat.attachment.editor.expand" });
    await user.click(button);

    expect(onToggleExpanded).toHaveBeenCalledTimes(1);
  });

  it("shows a Shrink button when expanded", () => {
    renderInSheet(
      <TestTextAttachmentEditorHeader
        filename="notes.md"
        onFilenameChange={vi.fn()}
        sizeBytesSource="hello"
        syntax="markdown"
        onSyntaxChange={vi.fn()}
        isExpanded
        onToggleExpanded={vi.fn()}
      />,
    );

    expect(screen.getByRole("button", { name: "chat.attachment.editor.shrink" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "chat.attachment.editor.expand" })).not.toBeInTheDocument();
  });

  it("renders the byte size computed from sizeBytesSource", () => {
    renderInSheet(
      <TestTextAttachmentEditorHeader
        filename="notes.md"
        onFilenameChange={vi.fn()}
        sizeBytesSource="hello"
        syntax="markdown"
        onSyntaxChange={vi.fn()}
        isExpanded={false}
        onToggleExpanded={vi.fn()}
      />,
    );

    expect(screen.getByText("5 B")).toBeInTheDocument();
  });

  it("renders syntax selection in the compact header row", () => {
    renderInSheet(
      <TestTextAttachmentEditorHeader
        filename="notes.md"
        onFilenameChange={vi.fn()}
        sizeBytesSource="hello"
        syntax="markdown"
        onSyntaxChange={vi.fn()}
        isExpanded={false}
        onToggleExpanded={vi.fn()}
      />,
    );

    expect(screen.getByRole("combobox", { name: "chat.attachment.editor.syntaxLabel" })).toBeInTheDocument();
  });
});
