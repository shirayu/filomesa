import { createRef } from "react";
import { vi } from "vitest";
import { useRegisterModalActivity } from "@/components/ui/modal-activity";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { render } from "@/test/utils/test-utils";
import { createMessageWithRole } from "@/types/chat";
import { trustedByteSize } from "@/types/semantic-types.gen";
import { InlineMessageEditor, type InlineMessageEditorProps } from "../../InlineMessageEditor";

export type InlineMessageEditorTestOverrides = {
  message: InlineMessageEditorProps["message"];
  editedContent: string;
  isSaving: boolean;
  isDiscardDialogOpen: boolean;
  showAssistantContinue: boolean;
  canKeepDescendants?: boolean;
  persistedMutationUnavailableReason?: string;
  onSubmit?: () => void;
  retainedImages: InlineMessageEditorProps["attachments"]["imageState"]["retainedImageParts"];
  pendingImages: InlineMessageEditorProps["attachments"]["imageState"]["pendingImages"];
  attachmentsCanSave: boolean;
  retainedTextAttachments: InlineMessageEditorProps["attachments"]["textState"]["retainedTextAttachmentParts"];
  pendingTextFiles: InlineMessageEditorProps["attachments"]["textState"]["pendingTextFiles"];
  textAttachmentsCanSave: boolean;
  initialTextAttachmentEditorKey: InlineMessageEditorProps["initialTextAttachmentEditorKey"];
  dropDisplay: InlineMessageEditorProps["drop"]["display"];
  onEditRetainedTextAttachment: InlineMessageEditorProps["attachments"]["textActions"]["editRetained"];
};

const ActiveModal = () => {
  useRegisterModalActivity();
  return null;
};

const buildMessageEditorProps = (overrideProps?: Partial<InlineMessageEditorTestOverrides>) => {
  const defaultMessage = createMessageWithRole("Hello world", "user");
  const controls = {
    onContentChange: vi.fn(),
    registerFieldset: vi.fn(),
    onAttachMenuOpenChange: vi.fn(),
    onTextAttachmentEditorDirtyChange: vi.fn(),
    onSave: vi.fn(),
    onSubmit: vi.fn(),
    onSaveWithDescendants: vi.fn(),
    onCancel: vi.fn(),
    onConfirmDiscard: vi.fn(),
    onDiscardDialogChange: vi.fn(),
    onContainerBlur: vi.fn(),
    onFilesSelected: vi.fn(),
    onRemoveRetained: vi.fn(),
    onRemovePending: vi.fn(),
    onRetryPending: vi.fn(),
    onRemoveRetainedTextAttachment: vi.fn(),
    onRemovePendingTextFile: vi.fn(),
    onEditRetainedTextAttachment:
      overrideProps?.onEditRetainedTextAttachment ?? vi.fn(() => ({ ok: false, reason: "empty_text" }) as const),
    onEditPendingTextFile: vi.fn(() => ({ ok: false, reason: "empty_text" }) as const),
  };
  const config = {
    message: defaultMessage,
    editedContent: extractDisplayText(defaultMessage),
    isSaving: false,
    isDiscardDialogOpen: false,
    onSubmit: controls.onSubmit,
    showAssistantContinue: false,
    retainedImages: [],
    pendingImages: [],
    attachmentsCanSave: true,
    dropDisplay: {
      isTargeted: false,
      isAvailable: false,
      unavailableReason: null,
    },
    retainedTextAttachments: [],
    pendingTextFiles: [],
    textAttachmentsCanSave: true,
    initialTextAttachmentEditorKey: null,
    ...overrideProps,
  };
  const props: InlineMessageEditorProps = {
    message: config.message,
    initialTextAttachmentEditorKey: config.initialTextAttachmentEditorKey,
    editing: {
      editedContent: config.editedContent,
      isSaving: config.isSaving,
      textareaRef: createRef<HTMLTextAreaElement>(),
      onContentChange: controls.onContentChange,
      onContainerBlur: controls.onContainerBlur,
      boundary: {
        registerFieldset: controls.registerFieldset,
        onAttachMenuOpenChange: controls.onAttachMenuOpenChange,
        onTextAttachmentEditorDirtyChange: controls.onTextAttachmentEditorDirtyChange,
      },
      targetRef: null,
    },
    saveActions: {
      onSave: controls.onSave,
      onSubmit: config.onSubmit,
      onCancel: controls.onCancel,
      showAssistantContinue: config.showAssistantContinue,
      canKeepDescendants: config.canKeepDescendants,
      onSaveWithDescendants: controls.onSaveWithDescendants,
      persistedMutationUnavailableReason: config.persistedMutationUnavailableReason,
    },
    discardDialog: {
      isOpen: config.isDiscardDialogOpen,
      onConfirm: controls.onConfirmDiscard,
      onOpenChange: controls.onDiscardDialogChange,
    },
    attachments: {
      imageState: {
        retainedImageParts: config.retainedImages,
        pendingImages: config.pendingImages,
        canSave: config.attachmentsCanSave,
        isUploading: false,
        knownTotalBytes: trustedByteSize(0),
        exceedsLimit: false,
      },
      imageActions: {
        begin: vi.fn(),
        ingest: vi.fn(async () => ({ accepted: [], rejected: [] })),
        removeRetained: controls.onRemoveRetained,
        removePending: controls.onRemovePending,
        retryPending: controls.onRetryPending,
        buildImageParts: vi.fn(async () => []),
        saveSucceeded: vi.fn(),
        saveFailed: vi.fn(async () => {}),
        discard: vi.fn(async () => {}),
        getGeneration: vi.fn(() => 0),
      },
      audioState: {
        retainedAudioParts: [],
        pendingAudios: [],
        canSave: true,
        isUploading: false,
        knownTotalBytes: trustedByteSize(0),
        exceedsLimit: false,
      },
      audioActions: {
        begin: vi.fn(),
        ingest: vi.fn(async () => ({ accepted: [], rejected: [] })),
        removeRetained: vi.fn(),
        removePending: vi.fn(),
        retryPending: vi.fn(),
        buildAudioParts: vi.fn(async () => []),
        saveSucceeded: vi.fn(),
        saveFailed: vi.fn(async () => {}),
        discard: vi.fn(async () => {}),
        getGeneration: vi.fn(() => 0),
      },
      textState: {
        retainedTextAttachmentParts: config.retainedTextAttachments,
        pendingTextFiles: config.pendingTextFiles,
        knownTotalBytes: trustedByteSize(0),
        exceedsLimit: false,
        canSave: config.textAttachmentsCanSave,
      },
      textActions: {
        begin: vi.fn(),
        ingest: vi.fn(async () => ({ accepted: [], rejected: [] })),
        removeRetained: controls.onRemoveRetainedTextAttachment,
        removePending: controls.onRemovePendingTextFile,
        editRetained: controls.onEditRetainedTextAttachment,
        editPending: controls.onEditPendingTextFile,
        buildTextAttachmentParts: vi.fn(() => []),
        saveSucceeded: vi.fn(),
        discard: vi.fn(),
      },
    },
    drop: {
      display: config.dropDisplay,
      onFilesSelected: controls.onFilesSelected,
    },
  };
  return { controls, props };
};

export const renderMessageEditor = (overrideProps?: Partial<InlineMessageEditorTestOverrides>) => {
  const { controls, props } = buildMessageEditorProps(overrideProps);
  const element = <InlineMessageEditor {...props} />;
  const utils = render(element);
  return { element, props: controls, ...utils };
};

export const renderMessageEditorWithActiveModal = (overrideProps?: Partial<InlineMessageEditorTestOverrides>) => {
  const { controls, props } = buildMessageEditorProps(overrideProps);
  const utils = render(
    <>
      <InlineMessageEditor {...props} />
      <ActiveModal />
    </>,
  );
  return { props: controls, ...utils };
};
