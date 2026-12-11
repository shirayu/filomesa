import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ComponentProps } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createTestMessage } from "@/features/chat/test-utils";
import { createInvalidPayload } from "@/test/utils/raw-boundary";
import { buildMediaAssetId, buildPartId } from "@/test/utils/semantic-type-builders";
import type { TextAttachmentPart } from "@/types/api/types.gen";
import { trustedClientAttachmentId } from "@/types/local-ids";
import {
  trustedByteSize,
  trustedTextAttachmentFilename,
  trustedTextAttachmentIdentity,
} from "@/types/semantic-types.gen";
import type { InlineMessageEditorProps } from "../editors/InlineMessageEditor";
import type { EditAttachmentActions } from "../hooks/useMessageEditAttachments.types";
import type { EditAudioAttachmentActions } from "../hooks/useMessageEditAudioAttachments.types";
import type { EditTextAttachmentActions } from "../hooks/useMessageEditTextAttachments.types";
import { MessageBody } from "./MessageBody";
import type { MessageBodyProps } from "./MessageBody.contracts";

const inlineEditorState = vi.hoisted((): { props: InlineMessageEditorProps | null } => ({ props: null }));

const attachmentIngestionMocks = vi.hoisted(() => ({
  filesToAttachmentItems: vi.fn((files: FileList | readonly File[]) =>
    Array.from(files, (file) => ({ kind: "file" as const, file })),
  ),
  splitAttachmentItemsByKind: vi.fn(),
}));

const reportIngestionMock = vi.hoisted(() => vi.fn());

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

vi.mock("@/components/ui/markdown", () => ({
  Markdown: ({ children }: { children: string }) => <div data-testid="markdown">{children}</div>,
}));

vi.mock("../editors", () => ({
  InlineMessageEditor: (props: InlineMessageEditorProps) => {
    inlineEditorState.props = props;
    return <div data-testid="message-editor">Message Editor</div>;
  },
}));

vi.mock("@/features/chat/attachments/attachmentIngestion", () => ({
  filesToAttachmentItems: attachmentIngestionMocks.filesToAttachmentItems,
  splitAttachmentItemsByKind: attachmentIngestionMocks.splitAttachmentItemsByKind,
}));

vi.mock("@/features/chat/attachments/useAttachmentIngestionFeedback", () => ({
  useAttachmentIngestionFeedback: () => ({ reportIngestion: reportIngestionMock }),
}));

const noop = () => {};
const asyncNoop = async () => {};

const createEditAttachmentActions = (overrides: Partial<EditAttachmentActions>): EditAttachmentActions => ({
  getGeneration: vi.fn(() => 0),
  begin: vi.fn(),
  ingest: vi.fn(async () => ({ accepted: [], rejected: [] })),
  removeRetained: vi.fn(),
  removePending: vi.fn(),
  retryPending: vi.fn(async () => {}),
  buildImageParts: vi.fn(async () => []),
  saveSucceeded: vi.fn(),
  saveFailed: vi.fn(async () => {}),
  discard: vi.fn(async () => {}),
  ...overrides,
});

const createEditAudioAttachmentActions = (
  overrides: Partial<EditAudioAttachmentActions>,
): EditAudioAttachmentActions => ({
  getGeneration: vi.fn(() => 0),
  begin: vi.fn(),
  ingest: vi.fn(async () => ({ accepted: [], rejected: [] })),
  removeRetained: vi.fn(),
  removePending: vi.fn(),
  retryPending: vi.fn(async () => {}),
  buildAudioParts: vi.fn(async () => []),
  saveSucceeded: vi.fn(),
  saveFailed: vi.fn(async () => {}),
  discard: vi.fn(async () => {}),
  ...overrides,
});

const createEditTextAttachmentActions = (overrides: Partial<EditTextAttachmentActions>): EditTextAttachmentActions => ({
  begin: vi.fn(),
  ingest: vi.fn(async () => ({ accepted: [], rejected: [] })),
  removeRetained: vi.fn(),
  removePending: vi.fn(),
  editRetained: vi.fn(() => ({ ok: true, identity: trustedTextAttachmentIdentity("id:part-attachment-1") }) as const),
  editPending: vi.fn(() => ({ ok: true, identity: trustedClientAttachmentId("client-attachment-1") }) as const),
  buildTextAttachmentParts: vi.fn(() => []),
  saveSucceeded: vi.fn(),
  discard: vi.fn(),
  ...overrides,
});

const requiredProps = {
  isEditing: false,
  canEnterEditMode: false,
  isReasoningExpanded: false,
  editedContent: "",
  isSavingEdit: false,
  isDiscardDialogOpen: false,
  editTextareaRef: { current: null },
  onReasoningExpandedChange: noop,
  setEditedContent: noop,
  saveEdit: asyncNoop,
  saveEditWithDescendants: asyncNoop,
  saveEditAndSubmit: asyncNoop,
  cancelEdit: noop,
  confirmDiscard: noop,
  setIsDiscardDialogOpen: noop,
  handleEditContainerBlur: noop,
  registerEditFieldset: noop,
  setIsAttachMenuOpen: noop,
  setIsTextAttachmentEditorDirty: noop,
  onCopyMessage: asyncNoop,
  onStartEdit: noop,
  t: (key: string) => key,
};

type MessageBodyComponentProps = ComponentProps<typeof MessageBody>;
type TestMessageBodyProps = {
  message: MessageBodyProps["message"];
  isEditing: boolean;
  canEnterEditMode: boolean;
  isReasoningExpanded: MessageBodyProps["reasoning"]["isExpanded"];
  onReasoningExpandedChange: MessageBodyProps["reasoning"]["onExpandedChange"];
  editedContent: MessageBodyProps["editing"]["editedContent"];
  isSavingEdit: MessageBodyProps["editing"]["isSavingEdit"];
  isDiscardDialogOpen: MessageBodyProps["editing"]["isDiscardDialogOpen"];
  editTextareaRef: MessageBodyProps["editing"]["editTextareaRef"];
  onStartEdit: MessageBodyProps["editingActions"]["startEdit"];
  saveEdit: MessageBodyProps["editingActions"]["saveEdit"];
  saveEditWithDescendants: MessageBodyProps["editingActions"]["saveEditWithDescendants"];
  saveEditAndSubmit: MessageBodyProps["editingActions"]["saveEditAndSubmit"];
  cancelEdit: MessageBodyProps["editingActions"]["cancelEdit"];
  confirmDiscard: MessageBodyProps["editingActions"]["confirmDiscard"];
  setIsDiscardDialogOpen: MessageBodyProps["editingActions"]["setIsDiscardDialogOpen"];
  handleEditContainerBlur: MessageBodyProps["editingActions"]["handleEditContainerBlur"];
  registerEditFieldset: MessageBodyProps["editingActions"]["registerEditFieldset"];
  setIsAttachMenuOpen: MessageBodyProps["editingActions"]["setIsAttachMenuOpen"];
  setIsTextAttachmentEditorDirty: MessageBodyProps["editingActions"]["setIsTextAttachmentEditorDirty"];
  setEditedContent: MessageBodyProps["editingActions"]["setEditedContent"];
  onCopyMessage: MessageBodyProps["actions"]["onCopyMessage"];
  onContinue?: MessageBodyProps["actions"]["onContinue"];
  editAttachments?: MessageBodyProps["editing"]["editAttachments"];
  editAudioAttachments?: MessageBodyProps["editing"]["editAudioAttachments"];
  editTextAttachments?: MessageBodyProps["editing"]["editTextAttachments"];
  editDropDisplay?: MessageBodyProps["editing"]["editDropDisplay"];
  editAttachmentActions?: MessageBodyProps["editingActions"]["editAttachments"];
  editAudioAttachmentActions?: MessageBodyProps["editingActions"]["editAudioAttachments"];
  editTextAttachmentActions?: MessageBodyProps["editingActions"]["editTextAttachments"];
  t?: (key: string) => string;
};

const toMessageBodyProps = (props: TestMessageBodyProps): MessageBodyComponentProps => ({
  message: props.message,
  isEditing: props.isEditing,
  interaction: { canEnterEditMode: props.canEnterEditMode },
  reasoning: {
    isExpanded: props.isReasoningExpanded,
    onExpandedChange: props.onReasoningExpandedChange,
  },
  editing: {
    editingMessage: null,
    initialTextAttachmentEditorKey: null,
    editedContent: props.editedContent,
    editDraft: null,
    isSavingEdit: props.isSavingEdit,
    isDiscardDialogOpen: props.isDiscardDialogOpen,
    editTextareaRef: props.editTextareaRef,
    editingTargetRef: null,
    editAttachments: props.editAttachments ?? {
      retainedImageParts: [],
      pendingImages: [],
      canSave: true,
      isUploading: false,
      knownTotalBytes: trustedByteSize(0),
      exceedsLimit: false,
    },
    editAudioAttachments: props.editAudioAttachments ?? {
      retainedAudioParts: [],
      pendingAudios: [],
      canSave: true,
      isUploading: false,
      knownTotalBytes: trustedByteSize(0),
      exceedsLimit: false,
    },
    editTextAttachments: props.editTextAttachments ?? {
      retainedTextAttachmentParts: [],
      pendingTextFiles: [],
      knownTotalBytes: trustedByteSize(0),
      exceedsLimit: false,
      canSave: true,
    },
    editDropDisplay: props.editDropDisplay ?? {
      isTargeted: false,
      isAvailable: false,
      unavailableReason: null,
    },
  },
  editingActions: {
    startEdit: props.onStartEdit,
    saveEdit: props.saveEdit,
    saveEditWithDescendants: props.saveEditWithDescendants,
    saveEditAndSubmit: props.saveEditAndSubmit,
    cancelEdit: props.cancelEdit,
    confirmDiscard: props.confirmDiscard,
    setIsDiscardDialogOpen: props.setIsDiscardDialogOpen,
    handleEditContainerBlur: props.handleEditContainerBlur,
    registerEditFieldset: props.registerEditFieldset,
    setIsAttachMenuOpen: props.setIsAttachMenuOpen,
    setIsTextAttachmentEditorDirty: props.setIsTextAttachmentEditorDirty,
    setEditedContent: props.setEditedContent,
    editAttachments: props.editAttachmentActions ?? createEditAttachmentActions({}),
    editAudioAttachments: props.editAudioAttachmentActions ?? createEditAudioAttachmentActions({}),
    editTextAttachments: props.editTextAttachmentActions ?? createEditTextAttachmentActions({}),
  },
  actions: {
    onCopyMessage: props.onCopyMessage,
    onContinue: props.onContinue,
  },
});

const TestMessageBody = (props: TestMessageBodyProps) => <MessageBody {...toMessageBodyProps(props)} />;

const textAttachmentPart = (overrides: Partial<TextAttachmentPart> = {}): TextAttachmentPart => ({
  id: buildPartId("part-attachment-1"),
  type: "text_attachment",
  filename: trustedTextAttachmentFilename("notes.md"),
  text: "attached file body",
  ...overrides,
});

describe("MessageBody - sent message rendering", () => {
  beforeEach(() => {
    inlineEditorState.props = null;
    attachmentIngestionMocks.filesToAttachmentItems.mockClear();
    attachmentIngestionMocks.splitAttachmentItemsByKind.mockReset();
    reportIngestionMock.mockClear();
  });

  it("renders a TextAttachmentPart from a sent message via MessageTextAttachmentParts", () => {
    const message = createTestMessage({
      id: "msg-1",
      role: "user",
      text: "Please review this file",
      parts: [{ type: "text", text: "Please review this file" }, textAttachmentPart()],
    });

    render(<TestMessageBody message={message} {...requiredProps} />);

    expect(screen.getByText("notes.md")).toBeInTheDocument();
  });

  it("lets an editable past message open the clicked text attachment editor", () => {
    const onStartEdit = vi.fn();
    const message = createTestMessage({
      id: "msg-edit-attachment",
      role: "user",
      text: "Please review this file",
      parts: [{ type: "text", text: "Please review this file" }, textAttachmentPart()],
    });

    render(<TestMessageBody message={message} {...requiredProps} canEnterEditMode onStartEdit={onStartEdit} />);

    fireEvent.click(screen.getByRole("button", { name: /editTextFile/ }));

    expect(onStartEdit).toHaveBeenCalledWith(message, {
      textAttachmentIdentity: trustedTextAttachmentIdentity(`id:${buildPartId("part-attachment-1")}`),
    });
  });

  it("does not render read-only attachment sections while the message editor is open", async () => {
    const message = createTestMessage({
      id: "msg-editing-attachment",
      role: "user",
      text: "Please review this file",
      parts: [{ type: "text", text: "Please review this file" }, textAttachmentPart()],
    });

    render(<TestMessageBody message={message} {...requiredProps} isEditing />);

    expect(await screen.findByTestId("message-editor")).toBeInTheDocument();
    expect(screen.queryByLabelText("chat.attachment.receivedTextAttachments")).not.toBeInTheDocument();
  });

  it("does not render the text attachment section when the message has no TextAttachmentPart", () => {
    const message = createTestMessage({
      id: "msg-2",
      role: "user",
      text: "Just plain text",
    });

    render(<TestMessageBody message={message} {...requiredProps} />);

    expect(screen.queryByLabelText("chat.attachment.receivedTextAttachments")).not.toBeInTheDocument();
  });

  it("does not render attachment content leaked into text_content by the backend search-index derivation", () => {
    // Reproduces Bug 2: after a save/refetch round-trip, the backend's text_content carries the
    // search-index value (TextPart + TextAttachmentPart joined), not the display body. The body
    // must be built from `parts` alone and never show the attachment text twice.
    const message = createTestMessage({
      id: "msg-4",
      role: "user",
      parts: [{ type: "text", text: "Please review this file" }, textAttachmentPart()],
    });

    render(<TestMessageBody message={message} {...requiredProps} />);

    expect(screen.getByText("Please review this file")).toBeInTheDocument();
    expect(screen.queryByText(/attached file body/)).not.toBeInTheDocument();
  });

  it("renders a local optimistic image part with representation URLs", () => {
    const message = createTestMessage({
      id: "msg-5",
      role: "user",
      parts: [
        { type: "text", text: "image caption" },
        {
          id: buildPartId("image-local"),
          type: "image",
          media_type: "image/png",
          media_asset_id: buildMediaAssetId("local-asset-id"),
          display_url: "/api/media/assets/local-asset-id/content?representation=display",
          full_url: "/api/media/assets/local-asset-id/content?representation=full",
          download_url: "/api/media/assets/local-asset-id/content?representation=download",
        },
      ],
    });

    render(<TestMessageBody message={message} {...requiredProps} />);

    expect(screen.getByRole("img", { name: "chat.attachment.imageAlt" })).toHaveAttribute(
      "src",
      "/api/media/assets/local-asset-id/content?representation=display",
    );
    expect(screen.queryByRole("img", { name: "chat.attachment.imageUnavailable" })).not.toBeInTheDocument();
  });

  it("keeps URL-less image fallback defensive at the message body boundary", () => {
    const message = createTestMessage({
      id: "msg-6",
      role: "user",
      parts: [
        { type: "text", text: "image caption" },
        {
          id: buildPartId("image-local"),
          type: "image",
          media_type: "image/png",
          media_asset_id: buildMediaAssetId("local-asset-id"),
        },
      ],
    });

    render(<TestMessageBody message={message} {...requiredProps} />);

    expect(screen.getByRole("img", { name: "chat.attachment.imageUnavailable" })).toBeInTheDocument();
    expect(screen.queryByRole("img", { name: "chat.attachment.imageAlt" })).not.toBeInTheDocument();
  });

  it("renders an input audio part as a playable transcript attachment", () => {
    const message = createTestMessage({
      id: "msg-audio",
      role: "user",
      parts: [
        { type: "text", text: "Please transcribe this" },
        {
          id: buildPartId("audio-local"),
          type: "input_audio",
          media_type: "audio/wav",
          media_asset_id: buildMediaAssetId("audio-asset-id"),
          format: "wav",
          display_url: "/api/media/assets/audio-asset-id/content?representation=display",
          full_url: "/api/media/assets/audio-asset-id/content?representation=full",
          download_url: "/api/media/assets/audio-asset-id/content?representation=download",
        },
      ],
    });

    render(<TestMessageBody message={message} {...requiredProps} />);

    expect(
      screen.getByRole("region", { name: "chat.attachment.receivedAudio" }).querySelector("audio"),
    ).toHaveAttribute("src", "/api/media/assets/audio-asset-id/content?representation=display");
  });

  it("routes edit attachment selections to image, audio, text, and unsupported feedback handlers", async () => {
    const imageFile = new File(["image"], "image.png", { type: "image/png" });
    const audioFile = new File(["audio"], "note.mp3", { type: "audio/mpeg" });
    const textFile = new File(["text"], "notes.txt", { type: "text/plain" });
    const unsupportedFile = new File(["binary"], "archive.bin", { type: "application/octet-stream" });
    const unsupported = [
      { item: { kind: "file" as const, file: unsupportedFile }, reason: "unsupported_type" as const },
    ];
    const imageItems = [{ kind: "file" as const, file: imageFile }];
    const audioItems = [{ kind: "file" as const, file: audioFile }];
    const textItems = [{ kind: "file" as const, file: textFile }];
    const ingestImages = vi.fn(async () => ({ accepted: [], rejected: [] }));
    const ingestAudios = vi.fn(async () => ({ accepted: [], rejected: [] }));
    const ingestText = vi.fn(async () => ({ accepted: [], rejected: [] }));
    let splitCall = 0;
    attachmentIngestionMocks.splitAttachmentItemsByKind.mockImplementation(async () => {
      splitCall += 1;
      if (splitCall === 1) return { imageItems, audioItems: [], textItems: [], unsupported: [] };
      if (splitCall === 2) return { imageItems: [], audioItems, textItems: [], unsupported: [] };
      if (splitCall === 3) return { imageItems: [], audioItems: [], textItems, unsupported: [] };
      return { imageItems: [], audioItems: [], textItems: [], unsupported };
    });
    const message = createTestMessage({
      id: "msg-edit-1",
      role: "user",
      text: "Editable",
    });

    render(
      <TestMessageBody
        message={message}
        {...requiredProps}
        isEditing
        editAttachmentActions={createEditAttachmentActions({
          ingest: ingestImages,
        })}
        editAudioAttachmentActions={createEditAudioAttachmentActions({
          ingest: ingestAudios,
        })}
        editTextAttachmentActions={createEditTextAttachmentActions({
          ingest: ingestText,
        })}
      />,
    );

    inlineEditorState.props?.drop.onFilesSelected(
      createInvalidPayload<FileList>([imageFile, audioFile, textFile, unsupportedFile]),
    );

    await waitFor(() => {
      expect(ingestImages).toHaveBeenNthCalledWith(1, imageItems);
      expect(ingestAudios).toHaveBeenNthCalledWith(1, audioItems);
      expect(ingestText).toHaveBeenNthCalledWith(1, textItems);
      expect(reportIngestionMock).toHaveBeenCalledWith({ accepted: [], rejected: unsupported });
    });
    expect(ingestImages.mock.invocationCallOrder[0]).toBeLessThan(ingestAudios.mock.invocationCallOrder[0]);
    expect(ingestAudios.mock.invocationCallOrder[0]).toBeLessThan(ingestText.mock.invocationCallOrder[0]);
  });

  it("does not invoke upload ingestion when edit attachment selection has only unsupported files", async () => {
    const unsupportedFile = new File(["binary"], "archive.bin", { type: "application/octet-stream" });
    const unsupported = [
      { item: { kind: "file" as const, file: unsupportedFile }, reason: "unsupported_type" as const },
    ];
    const ingestImages = vi.fn(async () => ({ accepted: [], rejected: [] }));
    const ingestText = vi.fn(async () => ({ accepted: [], rejected: [] }));
    attachmentIngestionMocks.splitAttachmentItemsByKind.mockResolvedValue({
      imageItems: [],
      audioItems: [],
      textItems: [],
      unsupported,
    });
    const message = createTestMessage({
      id: "msg-edit-2",
      role: "user",
      text: "Editable",
    });

    render(
      <TestMessageBody
        message={message}
        {...requiredProps}
        isEditing
        editAttachmentActions={createEditAttachmentActions({
          ingest: ingestImages,
        })}
        editTextAttachmentActions={createEditTextAttachmentActions({
          ingest: ingestText,
        })}
      />,
    );

    inlineEditorState.props?.drop.onFilesSelected(createInvalidPayload<FileList>([unsupportedFile]));

    await waitFor(() => {
      expect(reportIngestionMock).toHaveBeenCalledWith({ accepted: [], rejected: unsupported });
    });
    expect(ingestImages).not.toHaveBeenCalled();
    expect(ingestText).not.toHaveBeenCalled();
  });
});
