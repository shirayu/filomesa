import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { buildPartId } from "@/test/utils/semantic-type-builders";
import type { TextAttachmentPart } from "@/types/api/types.gen";
import { trustedTextAttachmentFilename } from "@/types/semantic-types.gen";
import { TextAttachmentPartRenderer } from "./TextAttachmentPartRenderer";

const { mockDownloadBlob } = vi.hoisted(() => ({ mockDownloadBlob: vi.fn() }));

vi.mock("@/lib/downloadFile", () => ({
  downloadBlob: mockDownloadBlob,
}));

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string, options?: Record<string, unknown>) => `${key}${options ? JSON.stringify(options) : ""}`,
  }),
}));

const part = (overrides: Partial<TextAttachmentPart> = {}): TextAttachmentPart => ({
  id: buildPartId("part-1"),
  type: "text_attachment",
  filename: trustedTextAttachmentFilename("notes.md"),
  text: "hello world",
  ...overrides,
});

describe("TextAttachmentPartRenderer", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    mockDownloadBlob.mockClear();
  });

  it("renders the filename", () => {
    render(<TextAttachmentPartRenderer part={part()} />);
    expect(screen.getByText("notes.md")).toBeInTheDocument();
  });

  it("expands the part inline when clicked", () => {
    const renderedPart = part();
    render(<TextAttachmentPartRenderer part={renderedPart} />);
    fireEvent.click(screen.getByRole("button"));
    expect(screen.getByText("hello world")).toBeInTheDocument();
    expect(screen.getByText("chat.attachment.downloadTextFile")).toBeInTheDocument();
  });

  it("starts attachment editing from the chip when editing is available", () => {
    const onEditAttachment = vi.fn();
    const renderedPart = part();
    render(<TextAttachmentPartRenderer part={renderedPart} onEditAttachment={onEditAttachment} />);

    fireEvent.click(screen.getByRole("button", { name: /editTextFile/ }));

    expect(onEditAttachment).toHaveBeenCalledWith(renderedPart);
    expect(screen.queryByText("hello world")).not.toBeInTheDocument();
  });

  it("downloads expanded text attachments as a text file", () => {
    render(<TextAttachmentPartRenderer part={part({ filename: trustedTextAttachmentFilename("export.txt") })} />);

    fireEvent.click(screen.getByRole("button", { name: /openTextFilePreview/ }));
    fireEvent.click(screen.getByRole("button", { name: "chat.attachment.downloadTextFile" }));

    expect(mockDownloadBlob).toHaveBeenCalledWith("hello world", "export.txt", "text/plain;charset=utf-8");
  });
});
