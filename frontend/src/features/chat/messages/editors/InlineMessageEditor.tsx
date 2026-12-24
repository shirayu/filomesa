import { CircleSlash2, UploadCloud } from "lucide-react";
import { type FocusEvent, type RefObject, useCallback, useState } from "react";
import { useTranslation } from "react-i18next";
import { useModalActivity } from "@/components/ui/modal-activity";
import type { MediaSelectionReason } from "@/features/chat/attachments/mediaSelection";
import { AutoExpandingTextarea, type ResizeEdge } from "@/features/chat/components/AutoExpandingTextarea";
import { ComposerAttachMenu } from "@/features/chat/components/ComposerAttachMenu";
import { MAX_IMAGE_ATTACHMENTS } from "@/features/chat/hooks/useImageAttachment";
import type { EditAttachmentOrderEntry, EditLibraryAttachment } from "@/features/chat/messages/editing";
import { getChatRoleStyle } from "@/features/chat/shared/roles";
import { cn } from "@/lib/utils";
import { MESSAGE_ROLE } from "@/types/api/contracts.gen";
import type { MediaResponseItem } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import type { TextAttachmentIdentity } from "@/types/semantic-types.gen";
import type { EditAttachmentActions, EditAttachmentState } from "../hooks/useMessageEditAttachments.types";
import type {
  EditAudioAttachmentActions,
  EditAudioAttachmentState,
} from "../hooks/useMessageEditAudioAttachments.types";
import type { EditTextAttachmentActions, EditTextAttachmentState } from "../hooks/useMessageEditTextAttachments.types";
import { EditAttachmentPreview } from "./EditAttachmentPreview";
import { computeEditDerivedState, createTextareaKeyDownHandler } from "./InlineMessageEditor.derivedState";
import type { InlineMessageEditorDrop, InlineMessageEditorSaveActions } from "./InlineMessageEditor.types";
import {
  InlineMessageEditorDiscardConfirmDialog,
  type InlineMessageEditorDiscardDialog,
} from "./InlineMessageEditorDiscardConfirmDialog";
import { InlineMessageEditorMediaLibrary } from "./InlineMessageEditorMediaLibrary";
import { MessageEditorToolbar } from "./MessageEditorToolbar";

const RESIZE_HANDLES: ResizeEdge[] = ["bottom"];

type InlineMessageEditorBoundary = {
  registerFieldset: (node: HTMLFieldSetElement | null) => void;
  onAttachMenuOpenChange: (open: boolean) => void;
  onTextAttachmentEditorDirtyChange: (dirty: boolean) => void;
};
type InlineMessageEditorEditing = {
  editedContent: string;
  textareaRef: RefObject<HTMLTextAreaElement | null>;
  isSaving: boolean;
  onContentChange: (value: string) => void;
  onContainerBlur: (event: FocusEvent<HTMLFieldSetElement>) => void;
  boundary: InlineMessageEditorBoundary;
  targetRef: ((node: HTMLElement | null) => void) | null;
};
type InlineMessageEditorAttachments = {
  imageState: EditAttachmentState;
  imageActions: EditAttachmentActions;
  audioState: EditAudioAttachmentState;
  audioActions: EditAudioAttachmentActions;
  textState: EditTextAttachmentState;
  textActions: EditTextAttachmentActions;
  attachmentOrder?: readonly EditAttachmentOrderEntry[];
  libraryAttachments?: readonly EditLibraryAttachment[];
  onRemoveLibraryAttachment?: (clientId: EditLibraryAttachment["clientId"]) => void;
  onReorder?: (fromIndex: number, toIndex: number) => void;
  onAddLibraryAttachment?: (item: MediaResponseItem) => boolean;
  getLibraryAttachmentDisabledReason?: (item: MediaResponseItem) => MediaSelectionReason | null;
};

export type InlineMessageEditorProps = {
  message: Message;
  initialTextAttachmentEditorKey?: TextAttachmentIdentity | null;
  editing: InlineMessageEditorEditing;
  saveActions: InlineMessageEditorSaveActions;
  discardDialog: InlineMessageEditorDiscardDialog;
  attachments: InlineMessageEditorAttachments;
  drop: InlineMessageEditorDrop;
};

export const InlineMessageEditor = ({
  message,
  initialTextAttachmentEditorKey = null,
  editing: { targetRef: editingTargetRef, textareaRef, ...editing },
  saveActions,
  discardDialog,
  attachments,
  drop,
}: InlineMessageEditorProps) => {
  const { t } = useTranslation();
  const { isModalActive } = useModalActivity();
  const [isTextAttachmentEditorDirty, setIsTextAttachmentEditorDirtyState] = useState(false);
  const [isMediaLibraryOpen, setIsMediaLibraryOpen] = useState(false);
  const setIsTextAttachmentEditorDirty = (dirty: boolean) => {
    setIsTextAttachmentEditorDirtyState(dirty);
    editing.boundary.onTextAttachmentEditorDirtyChange(dirty);
  };
  const registerFieldset = editing.boundary.registerFieldset;
  const registerEditorFieldset = useCallback(
    // biome-ignore lint/nursery/useReactCompiler: the rule cannot preserve this memoization although useExhaustiveDependencies accepts the list as complete
    (node: HTMLFieldSetElement | null) => {
      registerFieldset(node);
      editingTargetRef?.(node);
    },
    // biome-ignore lint/nursery/useReactCompiler: the rule cannot preserve this memoization although useExhaustiveDependencies accepts the list as complete
    [editingTargetRef, registerFieldset],
  );
  const resolvedEditAttachments = attachments.imageState;
  const resolvedEditAttachmentActions = attachments.imageActions;
  const resolvedEditAudioAttachments = attachments.audioState;
  const resolvedEditAudioAttachmentActions = attachments.audioActions;
  const resolvedEditTextAttachments = attachments.textState;
  const resolvedEditTextAttachmentActions = attachments.textActions;
  const resolvedLibraryAttachments = attachments.libraryAttachments ?? [];
  const resolvedLibraryImages = resolvedLibraryAttachments.flatMap((attachment) =>
    attachment.kind === "image" && attachment.part.type === "image" ? [attachment.part] : [],
  );
  const resolvedLibraryAudios = resolvedLibraryAttachments.flatMap((attachment) =>
    attachment.kind === "audio" && attachment.part.type === "input_audio" ? [attachment.part] : [],
  );
  const {
    retainedImageParts: resolvedRetainedImages,
    pendingImages: resolvedPendingImages,
    canSave: resolvedAttachmentsCanSave,
  } = resolvedEditAttachments;
  const {
    retainedAudioParts: resolvedRetainedAudios,
    pendingAudios: resolvedPendingAudios,
    canSave: resolvedAudioAttachmentsCanSave,
  } = resolvedEditAudioAttachments;
  const {
    retainedTextAttachmentParts: resolvedRetainedTextAttachments,
    pendingTextFiles: resolvedPendingTextFiles,
    canSave: resolvedTextAttachmentsCanSave,
  } = resolvedEditTextAttachments;

  const { hasAttachmentChanges, hasValidContent, isSaveDisabled, isSubmitDisabled, isAttachDisabled } =
    computeEditDerivedState(
      message,
      editing.editedContent,
      [...resolvedRetainedImages, ...resolvedLibraryImages],
      resolvedPendingImages,
      editing.isSaving,
      resolvedAttachmentsCanSave,
      Boolean(saveActions.onSubmit),
      {
        retained: resolvedRetainedTextAttachments,
        pending: resolvedPendingTextFiles,
        canSave: resolvedTextAttachmentsCanSave,
      },
      isModalActive || isTextAttachmentEditorDirty,
      {
        retained: [...resolvedRetainedAudios, ...resolvedLibraryAudios],
        pending: resolvedPendingAudios,
        canSave: resolvedAudioAttachmentsCanSave,
      },
      attachments.attachmentOrder,
    );
  const persistedMutationUnavailable = Boolean(saveActions.persistedMutationUnavailableReason);
  const resolvedSaveDisabled = isSaveDisabled || persistedMutationUnavailable;
  const resolvedSubmitDisabled = isSubmitDisabled || persistedMutationUnavailable;

  const handleTextareaKeyDown = createTextareaKeyDownHandler({
    onCancel: () => {
      if (!isTextAttachmentEditorDirty) saveActions.onCancel();
    },
    onSave: saveActions.onSave,
    onSubmit: saveActions.onSubmit,
    isSaveDisabled: resolvedSaveDisabled,
    isSubmitDisabled: resolvedSubmitDisabled,
  });

  const handleContainerBlur = (event: FocusEvent<HTMLFieldSetElement>) => {
    if (isTextAttachmentEditorDirty) return;
    editing.onContainerBlur(event);
  };

  return (
    <fieldset
      data-inline-message-editor-boundary="true"
      ref={registerEditorFieldset}
      className={cn(
        "relative space-y-2 rounded-md border border-input px-3 py-2 transition-colors",
        getChatRoleStyle(message.role).editBorder,
        drop.display.isAvailable && "bg-amber-50 ring-2 ring-amber-500 dark:bg-amber-950",
        drop.display.isTargeted && !drop.display.isAvailable && "bg-destructive/10 ring-2 ring-destructive",
      )}
      onBlur={handleContainerBlur}
      data-image-drop-target-active={drop.display.isTargeted}
    >
      {drop.display.isTargeted && (
        <div
          className={cn(
            "flex items-center gap-2 rounded-md border border-border border-dashed p-2 text-xs font-medium",
            drop.display.isAvailable
              ? "border-amber-500 text-amber-700 dark:text-amber-300"
              : "border-destructive text-destructive",
          )}
          role="status"
        >
          {drop.display.isAvailable ? (
            <>
              <UploadCloud className="size-4" />
              {t("chat.attachment.dragAndDropEditPrompt")}
            </>
          ) : (
            <>
              <CircleSlash2 className="size-4" />
              {drop.display.unavailableReason
                ? t(`chat.attachment.unavailable.${drop.display.unavailableReason}`)
                : t("chat.attachment.dropUnavailable")}
            </>
          )}
        </div>
      )}
      <AutoExpandingTextarea
        ref={textareaRef}
        value={editing.editedContent}
        onChange={(event) => editing.onContentChange(event.target.value)}
        maxRows={Number.POSITIVE_INFINITY}
        resizeHandles={RESIZE_HANDLES}
        onKeyDown={handleTextareaKeyDown}
        aria-label={t("chat.actions.edit")}
        className="border-0 bg-transparent p-0"
      />
      <div className="flex flex-wrap items-center gap-2">
        <ComposerAttachMenu
          onFilesSelected={drop.onFilesSelected}
          attachmentAction={{
            disabled: isAttachDisabled,
            disabledTitle: t("chat.attachment.maxReached", { max: MAX_IMAGE_ATTACHMENTS }),
          }}
          disabled={editing.isSaving}
          onOpenMediaLibrary={attachments.onAddLibraryAttachment ? () => setIsMediaLibraryOpen(true) : undefined}
          onOpenChange={editing.boundary.onAttachMenuOpenChange}
        />
        <EditAttachmentPreview
          source={{ message, attachmentOrder: attachments.attachmentOrder }}
          image={{ state: resolvedEditAttachments, actions: resolvedEditAttachmentActions }}
          audio={{ state: resolvedEditAudioAttachments, actions: resolvedEditAudioAttachmentActions }}
          text={{ state: resolvedEditTextAttachments, actions: resolvedEditTextAttachmentActions }}
          library={{
            attachments: resolvedLibraryAttachments,
            onRemove: attachments.onRemoveLibraryAttachment,
            onReorder: attachments.onReorder,
          }}
          disabled={editing.isSaving}
          textEditor={{
            initialOpenTextAttachmentKey: initialTextAttachmentEditorKey,
            onDirtyChange: setIsTextAttachmentEditorDirty,
          }}
        />
        {!hasValidContent && (
          <p className="text-xs text-destructive" role="alert">
            {t("chat.edit.emptyContent")}
          </p>
        )}
        {message.role === MESSAGE_ROLE.ASSISTANT && hasAttachmentChanges && (
          <p className="text-xs text-muted-foreground">{t("chat.edit.saveBeforeContinue")}</p>
        )}
      </div>
      {attachments.onAddLibraryAttachment && (
        <InlineMessageEditorMediaLibrary
          open={isMediaLibraryOpen}
          onOpenChange={setIsMediaLibraryOpen}
          assets={{
            retainedAssetIds: [...resolvedRetainedImages, ...resolvedRetainedAudios].map((part) => part.media_asset_id),
            pendingAssetIds: [
              ...resolvedPendingImages.flatMap((pending) => (pending.pendingKey ? [pending.pendingKey] : [])),
              ...resolvedPendingAudios.flatMap((pending) => (pending.pendingKey ? [pending.pendingKey] : [])),
            ],
            libraryAssetIds: resolvedLibraryAttachments.map((attachment) => attachment.assetId),
          }}
          onSelect={(item) => {
            if (attachments.onAddLibraryAttachment?.(item)) setIsMediaLibraryOpen(false);
          }}
          getItemDisabledReason={attachments.getLibraryAttachmentDisabledReason}
        />
      )}
      <MessageEditorToolbar
        messageRole={message.role}
        isSaving={editing.isSaving}
        availability={{
          disabled: {
            cancel: isTextAttachmentEditorDirty,
            save: resolvedSaveDisabled,
            submit: resolvedSubmitDisabled,
          },
          persistedMutationUnavailableReason: saveActions.persistedMutationUnavailableReason,
        }}
        actions={{
          onCancel: () => {
            if (!isTextAttachmentEditorDirty) saveActions.onCancel();
          },
          onSave: saveActions.onSave,
          onSaveWithDescendants: saveActions.onSaveWithDescendants,
          onSaveMenuOpenChange: editing.boundary.onAttachMenuOpenChange,
          onSubmit: saveActions.onSubmit,
          canKeepDescendants: saveActions.canKeepDescendants,
          showAssistantContinue: saveActions.showAssistantContinue,
        }}
      />

      <InlineMessageEditorDiscardConfirmDialog discardDialog={discardDialog} />
    </fieldset>
  );
};
