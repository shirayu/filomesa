import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { SaveResult } from "@/features/chat/attachments/textFileIngestion";
import { buildClientAttachmentId } from "@/test/utils/semantic-type-builders";
import { InlineTextAttachmentEditorPanel } from "./InlineTextAttachmentEditorPanel";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string, options?: Record<string, unknown>) => `${key}${options ? JSON.stringify(options) : ""}`,
  }),
}));

vi.mock("@uiw/react-codemirror", () => ({
  __esModule: true,
  default: ({ className }: { className?: string }) => <div className={className} data-testid="codemirror-mock" />,
  EditorView: { lineWrapping: {} },
}));

describe("InlineTextAttachmentEditorPanel", () => {
  it("starts compact and can be expanded", async () => {
    render(
      <InlineTextAttachmentEditorPanel
        item={{ filename: "notes.md", text: "hello" }}
        onSave={vi.fn(() => ({ ok: true, identity: buildClientAttachmentId("client-1") }) satisfies SaveResult)}
        onClose={vi.fn()}
        onDirtyChange={vi.fn()}
      />,
    );

    const editor = await screen.findByTestId("codemirror-mock");
    expect(editor).toHaveClass("max-h-[32vh]");

    fireEvent.click(screen.getByRole("button", { name: "chat.attachment.editor.expand" }));

    expect(screen.getByTestId("codemirror-mock")).toHaveClass("h-[70vh]");
    expect(screen.getByRole("button", { name: "chat.attachment.editor.shrink" })).toBeInTheDocument();
  });
});
