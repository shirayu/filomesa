import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { AttachedTextFile, SaveResult } from "@/features/chat/attachments/textFileIngestion";
import { trustedClientAttachmentId } from "@/types/local-ids";
import { trustedByteSize, trustedTextAttachmentFilename } from "@/types/semantic-types.gen";
import { TextAttachmentPreview } from "./TextAttachmentPreview";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string, options?: Record<string, unknown>) => `${key}${options ? JSON.stringify(options) : ""}`,
  }),
}));

vi.mock("@/features/chat/components/InlineTextAttachmentEditorPanel", () => ({
  InlineTextAttachmentEditorPanel: ({
    item,
    onSave,
    onDirtyChange,
  }: {
    item: { filename: string; text: string };
    onSave: (text: string, filename: string) => SaveResult;
    onDirtyChange: (isDirty: boolean) => void;
  }) => (
    <div data-testid="inline-text-attachment-editor">
      <span>{item.filename}</span>
      <button type="button" onClick={() => onDirtyChange(true)}>
        mark dirty
      </button>
      <button type="button" onClick={() => onSave("edited", "renamed.md")}>
        save inline
      </button>
    </div>
  ),
}));

const file = (overrides: Partial<AttachedTextFile> = {}): AttachedTextFile => ({
  clientId: trustedClientAttachmentId("client-1"),
  name: trustedTextAttachmentFilename("notes.md"),
  sizeBytes: trustedByteSize(11),
  text: "hello world",
  ...overrides,
});

describe("TextAttachmentPreview", () => {
  const defaultProps = {
    onRemove: vi.fn(),
    onRestore: vi.fn(),
    onEdit: vi.fn(() => ({ ok: true, identity: trustedClientAttachmentId("client-1") }) as const),
  };

  it("renders nothing when there are no files", () => {
    const { container } = render(<TextAttachmentPreview files={[]} {...defaultProps} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("renders a card per file", () => {
    render(<TextAttachmentPreview files={[file()]} {...defaultProps} />);
    expect(screen.getByText("notes.md")).toBeInTheDocument();
  });

  it("opens an inline editor and saves through onEdit when the card is clicked", () => {
    const onEdit = vi.fn(() => ({ ok: true, identity: trustedClientAttachmentId("client-1") }) as const);
    const renderedFile = file();
    render(<TextAttachmentPreview files={[renderedFile]} {...defaultProps} onEdit={onEdit} />);
    fireEvent.click(screen.getByText("notes.md"));
    expect(screen.getByTestId("inline-text-attachment-editor")).toBeInTheDocument();
    expect(
      screen.getAllByRole("button").find((button) => button.getAttribute("aria-current") === "true"),
    ).toBeDefined();
    fireEvent.click(screen.getByText("save inline"));
    expect(onEdit).toHaveBeenCalledWith(renderedFile.clientId, "edited", "renamed.md");
  });

  it("keeps dirty editor changes active until discard is confirmed before switching files", () => {
    render(
      <TextAttachmentPreview
        files={[
          file({ clientId: trustedClientAttachmentId("client-1"), name: trustedTextAttachmentFilename("first.md") }),
          file({ clientId: trustedClientAttachmentId("client-2"), name: trustedTextAttachmentFilename("second.md") }),
        ]}
        {...defaultProps}
      />,
    );

    fireEvent.click(screen.getByText("first.md"));
    fireEvent.click(screen.getByText("mark dirty"));
    fireEvent.click(screen.getByText("second.md"));

    expect(screen.getByTestId("inline-text-attachment-editor")).toHaveTextContent("first.md");
    expect(screen.getByText("chat.attachment.editor.discardTitle")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "chat.attachment.editor.discardConfirm" }));

    expect(screen.getByTestId("inline-text-attachment-editor")).toHaveTextContent("second.md");
    expect(screen.queryByText("chat.attachment.editor.discardTitle")).not.toBeInTheDocument();
  });

  it("calls onRemove without opening the inline editor when the remove button is clicked", () => {
    const onRemove = vi.fn();
    render(<TextAttachmentPreview files={[file()]} {...defaultProps} onRemove={onRemove} />);
    fireEvent.click(screen.getByRole("button", { name: /removeTextFile/ }));
    expect(onRemove).toHaveBeenCalledWith(trustedClientAttachmentId("client-1"));
    expect(screen.queryByTestId("inline-text-attachment-editor")).not.toBeInTheDocument();
  });

  it("calls onRestore without opening the inline editor when the restore button is clicked", () => {
    const onRestore = vi.fn();
    render(<TextAttachmentPreview files={[file()]} {...defaultProps} onRestore={onRestore} />);
    fireEvent.click(screen.getByRole("button", { name: /restoreTextFile/ }));
    expect(onRestore).toHaveBeenCalledWith(trustedClientAttachmentId("client-1"));
    expect(screen.queryByTestId("inline-text-attachment-editor")).not.toBeInTheDocument();
  });
});
