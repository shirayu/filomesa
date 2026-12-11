import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { buildMediaAssetId, buildPartId } from "@/test/utils/semantic-type-builders";
import { fireEvent, screen, within } from "@/test/utils/test-utils";
import type { TextAttachmentPart } from "@/types/api/types.gen";
import type { RenderableImagePart } from "@/types/chat";
import { createMessageWithRole } from "@/types/chat";
import { trustedClientAttachmentId } from "@/types/local-ids";
import {
  trustedByteSize,
  trustedTextAttachmentFilename,
  trustedTextAttachmentIdentity,
} from "@/types/semantic-types.gen";
import {
  renderMessageEditor,
  renderMessageEditorWithActiveModal,
} from "./__tests__/fixtures/inlineMessageEditorFixture";

vi.mock("@/features/chat/components/InlineTextAttachmentEditorPanel", () => ({
  InlineTextAttachmentEditorPanel: ({
    item,
    onDirtyChange,
  }: {
    item: { filename: string; text: string };
    onDirtyChange: (isDirty: boolean) => void;
  }) => (
    <div data-testid="inline-text-attachment-editor">
      <span>{item.filename}</span>
      <button type="button" onClick={() => onDirtyChange(true)}>
        mark attachment dirty
      </button>
    </div>
  ),
}));

const retainedImage = {
  id: buildPartId("image-1"),
  type: "image",
  media_type: "image/png",
  media_asset_id: buildMediaAssetId("image-asset-id"),
  filename: "retained.png",
  original_size_bytes: null,
  quality_hint: "auto",
} satisfies RenderableImagePart;

const retainedTextAttachment = {
  id: buildPartId("text-1"),
  type: "text_attachment",
  filename: trustedTextAttachmentFilename("notes.md"),
  text: "hello",
} satisfies TextAttachmentPart;

describe("InlineMessageEditor", () => {
  it("calls onContentChange when textarea value changes", () => {
    const { props } = renderMessageEditor();
    const textarea = screen.getByRole("textbox");
    fireEvent.change(textarea, { target: { value: "Updated message" } });
    expect(props.onContentChange).toHaveBeenCalledWith("Updated message");
  });

  it("shows available and unavailable drop target states", () => {
    const available = renderMessageEditor({
      dropDisplay: { isTargeted: true, isAvailable: true, unavailableReason: null },
    });
    expect(screen.getByRole("status")).toHaveTextContent("Drop images here to attach to the message being edited");
    expect(available.container.querySelector("fieldset")).toHaveClass("ring-amber-500");
    available.unmount();

    const unavailable = renderMessageEditor({
      dropDisplay: { isTargeted: true, isAvailable: false, unavailableReason: "saving" },
    });
    expect(screen.getByRole("status")).toHaveTextContent("Wait for the message edit to finish saving.");
    expect(unavailable.container.querySelector("fieldset")).toHaveClass("ring-destructive");
  });

  it("enables save and submit buttons only when content changes", () => {
    const initialRender = renderMessageEditor();
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Resend" })).toBeDisabled();
    initialRender.unmount();

    const message = createMessageWithRole("Original", "user");
    renderMessageEditor({
      message,
      editedContent: "Modified",
    });
    expect(screen.getByRole("button", { name: "Save" })).not.toBeDisabled();
    expect(screen.getByRole("button", { name: "Resend" })).not.toBeDisabled();
  });

  it("saves with follow-ups from the Save options menu", async () => {
    const user = userEvent.setup();
    const { props } = renderMessageEditor({
      editedContent: "Modified",
      canKeepDescendants: true,
    });

    expect(screen.queryByRole("checkbox", { name: "Save with follow-ups" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Save options" }));
    expect(props.onAttachMenuOpenChange).toHaveBeenCalledWith(true);
    await user.click(await screen.findByRole("menuitem", { name: "Save with follow-ups" }));
    expect(props.onSaveWithDescendants).toHaveBeenCalledOnce();
  });

  it("disables actions while saving", () => {
    const message = createMessageWithRole("Original", "user");
    renderMessageEditor({
      message,
      editedContent: "Modified",
      isSaving: true,
    });

    expect(screen.getByRole("button", { name: /saving/i })).toBeDisabled();
    expect(screen.getByRole("button", { name: /resending/i })).toBeDisabled();
  });

  it("keeps the edit draft and Cancel available while canonical recovery disables Save and Resend", () => {
    const message = createMessageWithRole("Original", "user");
    renderMessageEditor({
      message,
      editedContent: "Preserved draft",
      persistedMutationUnavailableReason: "Review the newer chat update before changing this chat.",
    });

    expect(screen.getByRole("textbox")).toHaveValue("Preserved draft");
    expect(screen.getByRole("textbox")).toBeEnabled();
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Save" })).toHaveAttribute(
      "title",
      "Review the newer chat update before changing this chat.",
    );
    expect(screen.getByRole("button", { name: "Resend" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Cancel" })).toBeEnabled();
  });

  it("calls handlers for save, submit, cancel, and blur", () => {
    const message = createMessageWithRole("Original", "user");
    const { props, container } = renderMessageEditor({
      message,
      editedContent: "Modified",
    });

    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(props.onSave).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("button", { name: "Resend" }));
    expect(props.onSubmit).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(props.onCancel).toHaveBeenCalledTimes(1);

    const fieldset = container.querySelector("fieldset");
    expect(fieldset).not.toBeNull();
    expect(props.registerFieldset).toHaveBeenCalledWith(fieldset);

    fireEvent.blur(fieldset!);
    expect(props.onContainerBlur).toHaveBeenCalled();
  });

  it("keeps the editor boundary attached across rerenders", () => {
    const message = createMessageWithRole("Original", "user");
    const { element, props, rerender } = renderMessageEditor({
      message,
      editedContent: "Modified",
    });

    props.registerFieldset.mockClear();
    rerender(element);

    expect(props.registerFieldset).not.toHaveBeenCalledWith(null);
  });

  it("renders continue button for assistant messages when enabled", () => {
    const assistantMessage = createMessageWithRole("Assistant reply", "assistant");
    renderMessageEditor({
      message: assistantMessage,
      editedContent: "Assistant reply",
      showAssistantContinue: true,
    });

    expect(screen.getByRole("button", { name: "Continue" })).toBeInTheDocument();
  });

  it("handles keyboard shortcuts for submit, save and cancel", () => {
    const message = createMessageWithRole("Original", "user");
    const { props } = renderMessageEditor({
      message,
      editedContent: "Modified",
    });

    const textarea = screen.getByRole("textbox");
    fireEvent.keyDown(textarea, { key: "Escape" });
    expect(props.onCancel).toHaveBeenCalled();

    fireEvent.keyDown(textarea, { key: "Enter" });
    expect(props.onSubmit).toHaveBeenCalled();

    fireEvent.keyDown(textarea, { key: "Enter", ctrlKey: true });
    expect(props.onSave).toHaveBeenCalled();
  });

  it("keeps newline behavior on Shift+Enter", () => {
    const message = createMessageWithRole("Original", "user");
    const { props } = renderMessageEditor({
      message,
      editedContent: "Modified",
    });

    const textarea = screen.getByRole("textbox");
    fireEvent.keyDown(textarea, { key: "Enter", shiftKey: true });

    expect(props.onSubmit).not.toHaveBeenCalled();
    expect(props.onSave).not.toHaveBeenCalled();
  });

  it("falls back to save on Enter when submit is not available", () => {
    const message = createMessageWithRole("Original", "assistant");
    const { props } = renderMessageEditor({
      message,
      editedContent: "Modified",
      onSubmit: undefined,
    });

    const textarea = screen.getByRole("textbox");
    fireEvent.keyDown(textarea, { key: "Enter" });

    expect(props.onSave).toHaveBeenCalled();
  });

  it("shows discard dialog and triggers dialog callbacks", () => {
    const { props } = renderMessageEditor({
      isDiscardDialogOpen: true,
    });

    const dialog = screen.getByRole("alertdialog");
    expect(dialog).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole("button", { name: "Discard" }));
    expect(props.onConfirmDiscard).toHaveBeenCalled();

    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(props.onDiscardDialogChange).toHaveBeenCalledWith(false);
  });

  it("enables image-only changes and removes retained images individually", () => {
    const message = createMessageWithRole("Original", "user");
    message.parts.push(retainedImage);
    const removed = renderMessageEditor({
      message,
      retainedImages: [],
    });

    expect(screen.getByRole("button", { name: "Save" })).toBeEnabled();
    removed.unmount();

    const retained = renderMessageEditor({
      message,
      retainedImages: [retainedImage],
    });
    expect(screen.getByText("retained.png")).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Remove image 1" }));
    expect(retained.props.onRemoveRetained).toHaveBeenCalled();
  });

  it("uses the picker and exposes pending upload retry and removal", () => {
    const pendingImage = {
      clientId: trustedClientAttachmentId("pending-1"),
      name: "failed.png",
      previewUrl: "blob:failed",
      blob: new Blob(["image"], { type: "image/png" }),
      originalSizeBytes: trustedByteSize(5),
      mimeType: "image/png",
      contentType: null,
      pendingKey: null,
      uploadId: null,
      expiresAt: null,
      state: "failed" as const,
      error: "Upload failed",
      errorCode: null,
      failureKind: "network" as const,
      retryable: true,
    };
    const { props, container } = renderMessageEditor({ pendingImages: [pendingImage] });

    expect(screen.getByText("failed.png")).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Retry upload of failed.png" }));
    expect(props.onRetryPending).toHaveBeenCalledWith(trustedClientAttachmentId("pending-1"));
    fireEvent.click(screen.getByRole("button", { name: "Remove failed.png" }));
    expect(props.onRemovePending).toHaveBeenCalledWith(trustedClientAttachmentId("pending-1"));

    const file = new File(["image"], "new.png", { type: "image/png" });
    const input = container.querySelector<HTMLInputElement>('input[type="file"]');
    expect(input).not.toBeNull();
    fireEvent.change(input!, { target: { files: [file] } });
    expect(props.onFilesSelected).toHaveBeenCalled();
  });

  it("disables assistant continue for image changes and omits submit for system messages", () => {
    const assistant = createMessageWithRole("Reply", "assistant");
    const assistantRender = renderMessageEditor({
      message: assistant,
      editedContent: "Changed reply",
      retainedImages: [retainedImage],
      showAssistantContinue: true,
    });
    expect(screen.getByRole("button", { name: "Continue" })).toBeDisabled();
    expect(screen.getByText(/Save image changes before continuing/)).toBeInTheDocument();
    assistantRender.unmount();

    const system = createMessageWithRole("Instruction", "system");
    renderMessageEditor({ message: system, editedContent: "Changed instruction" });
    expect(screen.queryByRole("button", { name: "Resend" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Continue" })).not.toBeInTheDocument();
  });

  it("disables message save and submit while an inline text attachment editor is dirty", () => {
    const message = createMessageWithRole("Original", "user");
    message.parts.push(retainedTextAttachment);
    renderMessageEditor({
      message,
      editedContent: "Modified",
      retainedTextAttachments: [retainedTextAttachment],
      onEditRetainedTextAttachment: vi.fn(
        () => ({ ok: true, identity: trustedTextAttachmentIdentity(`id:${retainedTextAttachment.id}`) }) as const,
      ),
    });

    fireEvent.click(screen.getByText("notes.md"));
    expect(screen.getByRole("button", { name: "Save" })).toBeEnabled();

    fireEvent.click(screen.getByText("mark attachment dirty"));

    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Resend" })).toBeDisabled();
  });

  it("opens the requested retained text attachment editor immediately", () => {
    const message = createMessageWithRole("Original", "user");
    message.parts.push(retainedTextAttachment);
    renderMessageEditor({
      message,
      editedContent: "Modified",
      retainedTextAttachments: [retainedTextAttachment],
      initialTextAttachmentEditorKey: trustedTextAttachmentIdentity(`id:${retainedTextAttachment.id}`),
      onEditRetainedTextAttachment: vi.fn(
        () => ({ ok: true, identity: trustedTextAttachmentIdentity(`id:${retainedTextAttachment.id}`) }) as const,
      ),
    });

    expect(screen.getByTestId("inline-text-attachment-editor")).toBeInTheDocument();
  });

  it("blocks outer cancel, escape, and blur while an inline text attachment editor is dirty", () => {
    const message = createMessageWithRole("Original", "user");
    message.parts.push(retainedTextAttachment);
    const { props, container } = renderMessageEditor({
      message,
      editedContent: "Modified",
      retainedTextAttachments: [retainedTextAttachment],
      onEditRetainedTextAttachment: vi.fn(
        () => ({ ok: true, identity: trustedTextAttachmentIdentity("id:text-1") }) as const,
      ),
    });

    fireEvent.click(screen.getByText("notes.md"));
    fireEvent.click(screen.getByText("mark attachment dirty"));

    const cancelButton = screen.getByRole("button", { name: "Cancel" });
    expect(cancelButton).toBeDisabled();
    fireEvent.click(cancelButton);
    fireEvent.keyDown(screen.getByRole("textbox"), { key: "Escape" });

    const fieldset = container.querySelector("fieldset");
    expect(fieldset).not.toBeNull();
    fireEvent.blur(fieldset!);

    expect(props.onCancel).not.toHaveBeenCalled();
    expect(props.onContainerBlur).not.toHaveBeenCalled();
  });

  describe("blocked while a Sheet/Dialog is open (useModalActivity)", () => {
    it("disables the Save and Resend buttons even with changed content", () => {
      const message = createMessageWithRole("Original", "user");
      renderMessageEditorWithActiveModal({
        message,
        editedContent: "Modified",
      });

      expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
      expect(screen.getByRole("button", { name: "Resend" })).toBeDisabled();
    });

    it("blocks Ctrl+Enter save and plain-Enter submit keyboard shortcuts", () => {
      const message = createMessageWithRole("Original", "user");
      const { props } = renderMessageEditorWithActiveModal({
        message,
        editedContent: "Modified",
      });

      const textarea = screen.getByRole("textbox");
      fireEvent.keyDown(textarea, { key: "Enter" });
      fireEvent.keyDown(textarea, { key: "Enter", ctrlKey: true });

      expect(props.onSave).not.toHaveBeenCalled();
      expect(props.onSubmit).not.toHaveBeenCalled();
    });

    it("still allows Escape-to-cancel while a modal is active", () => {
      const message = createMessageWithRole("Original", "user");
      const { props } = renderMessageEditorWithActiveModal({
        message,
        editedContent: "Modified",
      });

      fireEvent.keyDown(screen.getByRole("textbox"), { key: "Escape" });

      expect(props.onCancel).toHaveBeenCalled();
    });
  });
});
