import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type React from "react";
import { describe, expect, it, vi } from "vitest";
import type { SaveResult } from "@/features/chat/attachments/textFileIngestion";
import { buildMediaAssetId, buildPartId } from "@/test/utils/semantic-type-builders";
import type { TextAttachmentPart } from "@/types/api/types.gen";
import type { RenderableInputAudioPart } from "@/types/chat";
import { trustedClientAttachmentId } from "@/types/local-ids";
import {
  type TextAttachmentIdentity,
  trustedAudioPartIdentity,
  trustedByteSize,
  trustedTextAttachmentFilename,
  trustedTextAttachmentIdentity,
} from "@/types/semantic-types.gen";
import { EditAttachmentPreview } from "./EditAttachmentPreview";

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
      <button type="button" onClick={() => onSave("hello world", item.filename)}>
        save-current
      </button>
      <button type="button" onClick={() => onSave("body v2", "renamed.txt")}>
        save-renamed
      </button>
      <button type="button" onClick={() => onSave("body v3", "renamed-again.txt")}>
        save-renamed-again
      </button>
      <button type="button" onClick={() => onSave("body", "   ")}>
        save-invalid
      </button>
      <button type="button" onClick={() => onSave("body", "final.txt")}>
        save-final
      </button>
      <button type="button" onClick={() => onDirtyChange(true)}>
        mark-dirty
      </button>
    </div>
  ),
}));

const textPart = (overrides: Partial<TextAttachmentPart> = {}): TextAttachmentPart => ({
  id: undefined,
  type: "text_attachment",
  filename: trustedTextAttachmentFilename("pasted-text.txt"),
  text: "hello",
  ...overrides,
});

const textAttachmentIdentity = (value: string): TextAttachmentIdentity => trustedTextAttachmentIdentity(value);

type PreviewProps = React.ComponentProps<typeof EditAttachmentPreview>;
type TextEditorProps = NonNullable<PreviewProps["textEditor"]>;
type TestPreviewProps = {
  retainedImages?: PreviewProps["image"]["state"]["retainedImageParts"];
  pendingImages?: PreviewProps["image"]["state"]["pendingImages"];
  retainedAudios?: PreviewProps["audio"]["state"]["retainedAudioParts"];
  pendingAudios?: PreviewProps["audio"]["state"]["pendingAudios"];
  retainedTextAttachments?: PreviewProps["text"]["state"]["retainedTextAttachmentParts"];
  pendingTextFiles?: PreviewProps["text"]["state"]["pendingTextFiles"];
  disabled: PreviewProps["disabled"];
  initialOpenTextAttachmentKey?: TextEditorProps["initialOpenTextAttachmentKey"];
  onRemoveRetained?: PreviewProps["image"]["actions"]["removeRetained"];
  onRemovePending?: PreviewProps["image"]["actions"]["removePending"];
  onRetryPending?: PreviewProps["image"]["actions"]["retryPending"];
  onRemoveRetainedAudio?: PreviewProps["audio"]["actions"]["removeRetained"];
  onRemovePendingAudio?: PreviewProps["audio"]["actions"]["removePending"];
  onRetryPendingAudio?: PreviewProps["audio"]["actions"]["retryPending"];
  onRemoveRetainedTextAttachment?: PreviewProps["text"]["actions"]["removeRetained"];
  onRemovePendingTextFile?: PreviewProps["text"]["actions"]["removePending"];
  onEditRetainedTextAttachment?: PreviewProps["text"]["actions"]["editRetained"];
  onEditPendingTextFile?: PreviewProps["text"]["actions"]["editPending"];
  onInlineTextAttachmentDirtyChange?: TextEditorProps["onDirtyChange"];
};

const defaultRejectedTextEdit: NonNullable<TestPreviewProps["onEditRetainedTextAttachment"]> = () => ({
  ok: false,
  reason: "empty_text",
});
const defaultRejectedPendingTextEdit: NonNullable<TestPreviewProps["onEditPendingTextFile"]> = () => ({
  ok: false,
  reason: "empty_text",
});

const toImageAttachmentPreviewGroup = (props: TestPreviewProps): PreviewProps["image"] => ({
  state: {
    retainedImageParts: props.retainedImages ?? [],
    pendingImages: props.pendingImages ?? [],
    canSave: true,
    isUploading: false,
    knownTotalBytes: trustedByteSize(0),
    exceedsLimit: false,
  },
  actions: {
    removeRetained: props.onRemoveRetained ?? vi.fn(),
    removePending: props.onRemovePending ?? vi.fn(),
    retryPending: props.onRetryPending ?? vi.fn(async () => {}),
  },
});

const toAudioAttachmentPreviewGroup = (props: TestPreviewProps): PreviewProps["audio"] => ({
  state: {
    retainedAudioParts: props.retainedAudios ?? [],
    pendingAudios: props.pendingAudios ?? [],
    canSave: true,
    isUploading: false,
    knownTotalBytes: trustedByteSize(0),
    exceedsLimit: false,
  },
  actions: {
    removeRetained: props.onRemoveRetainedAudio ?? vi.fn(),
    removePending: props.onRemovePendingAudio ?? vi.fn(),
    retryPending: props.onRetryPendingAudio ?? vi.fn(async () => {}),
  },
});

const toTextAttachmentPreviewGroup = (props: TestPreviewProps): PreviewProps["text"] => ({
  state: {
    retainedTextAttachmentParts: props.retainedTextAttachments ?? [],
    pendingTextFiles: props.pendingTextFiles ?? [],
    knownTotalBytes: trustedByteSize(0),
    exceedsLimit: false,
    canSave: true,
  },
  actions: {
    removeRetained: props.onRemoveRetainedTextAttachment ?? vi.fn(),
    removePending: props.onRemovePendingTextFile ?? vi.fn(),
    editRetained: props.onEditRetainedTextAttachment ?? defaultRejectedTextEdit,
    editPending: props.onEditPendingTextFile ?? defaultRejectedPendingTextEdit,
  },
});

const toEditAttachmentPreviewProps = (props: TestPreviewProps): PreviewProps => ({
  image: toImageAttachmentPreviewGroup(props),
  audio: toAudioAttachmentPreviewGroup(props),
  text: toTextAttachmentPreviewGroup(props),
  disabled: props.disabled,
  textEditor: {
    initialOpenTextAttachmentKey: props.initialOpenTextAttachmentKey,
    onDirtyChange: props.onInlineTextAttachmentDirtyChange,
  },
});

const TestEditAttachmentPreview = (props: TestPreviewProps) => (
  <EditAttachmentPreview {...toEditAttachmentPreviewProps(props)} />
);

describe("EditAttachmentPreview - text attachment onSave identity refresh", () => {
  it("passes the identity captured at click-time to onEditRetainedTextAttachment on first save", async () => {
    const user = userEvent.setup();
    const onEditRetainedTextAttachment = vi.fn(
      (): SaveResult<TextAttachmentIdentity> => ({
        ok: true,
        identity: textAttachmentIdentity("filename:pasted-text.txt"),
      }),
    );

    render(
      <TestEditAttachmentPreview
        retainedImages={[]}
        pendingImages={[]}
        disabled={false}
        onRemoveRetained={vi.fn()}
        onRemovePending={vi.fn()}
        onRetryPending={vi.fn()}
        retainedTextAttachments={[textPart()]}
        onEditRetainedTextAttachment={onEditRetainedTextAttachment}
      />,
    );

    await user.click(screen.getByText("pasted-text.txt"));
    await user.click(screen.getByText("save-current"));

    expect(onEditRetainedTextAttachment).toHaveBeenCalledWith(
      textAttachmentIdentity("filename:pasted-text.txt"),
      "hello world",
      "pasted-text.txt",
    );
  });

  it("uses the refreshed identity from a prior successful save for a second save in the same session", async () => {
    const user = userEvent.setup();
    const onEditRetainedTextAttachment = vi
      .fn<(identity: TextAttachmentIdentity, text: string, filename: string) => SaveResult<TextAttachmentIdentity>>()
      .mockReturnValueOnce({ ok: true, identity: textAttachmentIdentity("filename:renamed.txt") })
      .mockReturnValueOnce({ ok: true, identity: textAttachmentIdentity("filename:renamed-again.txt") });

    render(
      <TestEditAttachmentPreview
        retainedImages={[]}
        pendingImages={[]}
        disabled={false}
        onRemoveRetained={vi.fn()}
        onRemovePending={vi.fn()}
        onRetryPending={vi.fn()}
        retainedTextAttachments={[textPart()]}
        onEditRetainedTextAttachment={onEditRetainedTextAttachment}
      />,
    );

    await user.click(screen.getByText("pasted-text.txt"));

    // First save: renames the file, id-less identity shifts.
    await user.click(screen.getByText("save-renamed"));
    expect(onEditRetainedTextAttachment).toHaveBeenNthCalledWith(
      1,
      textAttachmentIdentity("filename:pasted-text.txt"),
      "body v2",
      "renamed.txt",
    );

    // Second save within the same still-open editor session must target the
    // identity returned by the first save, not the stale one captured at
    // click-time.
    await user.click(screen.getByText("save-renamed-again"));
    expect(onEditRetainedTextAttachment).toHaveBeenNthCalledWith(
      2,
      textAttachmentIdentity("filename:renamed.txt"),
      "body v3",
      "renamed-again.txt",
    );
  });

  it("does not update the tracked identity when a save is rejected", async () => {
    const user = userEvent.setup();
    const onEditRetainedTextAttachment = vi
      .fn<(identity: TextAttachmentIdentity, text: string, filename: string) => SaveResult<TextAttachmentIdentity>>()
      .mockReturnValueOnce({ ok: false, reason: "empty_filename" })
      .mockReturnValueOnce({ ok: true, identity: textAttachmentIdentity("filename:final.txt") });

    render(
      <TestEditAttachmentPreview
        retainedImages={[]}
        pendingImages={[]}
        disabled={false}
        onRemoveRetained={vi.fn()}
        onRemovePending={vi.fn()}
        onRetryPending={vi.fn()}
        retainedTextAttachments={[textPart()]}
        onEditRetainedTextAttachment={onEditRetainedTextAttachment}
      />,
    );

    await user.click(screen.getByText("pasted-text.txt"));

    await user.click(screen.getByText("save-invalid"));
    await user.click(screen.getByText("save-final"));

    // Both calls should still target the original identity, since the first
    // save failed and never advanced the tracked identity.
    expect(onEditRetainedTextAttachment).toHaveBeenNthCalledWith(
      1,
      textAttachmentIdentity("filename:pasted-text.txt"),
      "body",
      "   ",
    );
    expect(onEditRetainedTextAttachment).toHaveBeenNthCalledWith(
      2,
      textAttachmentIdentity("filename:pasted-text.txt"),
      "body",
      "final.txt",
    );
  });

  it("edits pending not-yet-saved text files inline", async () => {
    const user = userEvent.setup();
    const onEditPendingTextFile = vi.fn(
      (): SaveResult => ({ ok: true, identity: trustedClientAttachmentId("client-1") }),
    );

    render(
      <TestEditAttachmentPreview
        retainedImages={[]}
        pendingImages={[]}
        disabled={false}
        onRemoveRetained={vi.fn()}
        onRemovePending={vi.fn()}
        onRetryPending={vi.fn()}
        pendingTextFiles={[
          {
            clientId: trustedClientAttachmentId("client-1"),
            name: trustedTextAttachmentFilename("draft.txt"),
            sizeBytes: trustedByteSize(5),
            text: "hello",
          },
        ]}
        onEditPendingTextFile={onEditPendingTextFile}
      />,
    );

    await user.click(screen.getByText("draft.txt"));
    await user.click(screen.getByText("save-current"));

    expect(screen.getByTestId("inline-text-attachment-editor")).toBeInTheDocument();
    expect(onEditPendingTextFile).toHaveBeenCalledWith("client-1", "hello world", "draft.txt");
  });

  it("opens retained text attachments inline", async () => {
    const user = userEvent.setup();
    const onEditRetainedTextAttachment = vi.fn(
      (): SaveResult<TextAttachmentIdentity> => ({
        ok: true,
        identity: textAttachmentIdentity("filename:pasted-text.txt"),
      }),
    );

    render(
      <TestEditAttachmentPreview
        retainedImages={[]}
        pendingImages={[]}
        disabled={false}
        onRemoveRetained={vi.fn()}
        onRemovePending={vi.fn()}
        onRetryPending={vi.fn()}
        retainedTextAttachments={[textPart()]}
        onEditRetainedTextAttachment={onEditRetainedTextAttachment}
      />,
    );

    await user.click(screen.getByText("pasted-text.txt"));

    expect(screen.getByTestId("inline-text-attachment-editor")).toBeInTheDocument();
  });

  it("opens the requested retained text attachment immediately", async () => {
    const onEditRetainedTextAttachment = vi.fn(
      (): SaveResult<TextAttachmentIdentity> => ({
        ok: true,
        identity: textAttachmentIdentity("filename:pasted-text.txt"),
      }),
    );

    render(
      <TestEditAttachmentPreview
        retainedImages={[]}
        pendingImages={[]}
        disabled={false}
        onRemoveRetained={vi.fn()}
        onRemovePending={vi.fn()}
        onRetryPending={vi.fn()}
        retainedTextAttachments={[textPart()]}
        onEditRetainedTextAttachment={onEditRetainedTextAttachment}
        initialOpenTextAttachmentKey={textAttachmentIdentity("filename:pasted-text.txt")}
      />,
    );

    expect(screen.getByTestId("inline-text-attachment-editor")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /pasted-text.txt/ })).toHaveAttribute("aria-current", "true");
  });
});

const retainedAudioPart = (overrides: Partial<RenderableInputAudioPart> = {}): RenderableInputAudioPart => ({
  id: buildPartId("audio-part-1"),
  type: "input_audio",
  media_type: "audio/mpeg",
  media_asset_id: buildMediaAssetId("audio-asset-1"),
  format: "mp3",
  display_url: "/api/media/assets/audio-asset-1/content?representation=display",
  full_url: "/api/media/assets/audio-asset-1/content?representation=full",
  download_url: "/api/media/assets/audio-asset-1/content?representation=download",
  ...overrides,
});

describe("EditAttachmentPreview - audio attachment preview", () => {
  it("renders a retained audio part with a remove control (edit UI audio visibility regression)", async () => {
    const user = userEvent.setup();
    const onRemoveRetainedAudio = vi.fn();

    render(
      <TestEditAttachmentPreview
        disabled={false}
        retainedAudios={[retainedAudioPart()]}
        onRemoveRetainedAudio={onRemoveRetainedAudio}
      />,
    );

    expect(screen.getByLabelText("chat.attachment.receivedAudio")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /removeRetainedImage/ }).closest("li")).toHaveClass(
      "w-[320px]",
      "max-w-[calc(100vw-2rem)]",
    );
    await user.click(screen.getByRole("button", { name: /removeRetainedImage/ }));
    expect(onRemoveRetainedAudio).toHaveBeenCalledWith(trustedAudioPartIdentity(`id:${retainedAudioPart().id}`));
  });

  it("renders a pending uploading audio attachment", () => {
    render(
      <TestEditAttachmentPreview
        disabled={false}
        pendingAudios={[
          {
            clientId: trustedClientAttachmentId("client-audio-1"),
            name: "note.mp3",
            previewUrl: "blob:preview",
            blob: new Blob(),
            originalSizeBytes: trustedByteSize(100),
            mimeType: "audio/mpeg",
            format: "mp3",
            pendingKey: null,
            uploadId: null,
            expiresAt: null,
            state: "uploading",
            error: null,
            errorCode: null,
            failureKind: null,
            retryable: false,
          },
        ]}
      />,
    );

    expect(screen.getByText("note.mp3")).toBeInTheDocument();
    expect(screen.getByRole("status")).toBeInTheDocument();
  });

  it("renders an empty preview (no list) when there are no attachments of any kind", () => {
    const { container } = render(<TestEditAttachmentPreview disabled={false} />);

    expect(container).toBeEmptyDOMElement();
  });
});
