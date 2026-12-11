import type { KeyboardEvent } from "react";
import { MAX_IMAGE_ATTACHMENTS } from "@/features/chat/hooks/useImageAttachment";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import type { EditAttachmentOrderEntry } from "@/features/chat/messages/editing";
import {
  createSourceEditAttachmentOrder,
  type EditPendingAudio,
  type EditPendingImage,
  type EditPendingTextFile,
  getEditSubmitPolicy,
  haveSameAudioParts,
  haveSameImageParts,
  haveSameTextAttachmentParts,
} from "@/features/chat/messages/editing";
import { AUDIO_MAX_PER_MESSAGE } from "@/types/api/contracts.gen";
import type { TextAttachmentPart } from "@/types/api/types.gen";
import type { Message, RenderableImagePart, RenderableInputAudioPart } from "@/types/chat";

export interface TextareaKeyDownActions {
  onCancel: () => void;
  onSave: () => void;
  onSubmit: (() => void) | undefined;
  isSaveDisabled: boolean;
  isSubmitDisabled: boolean;
}

/** Resolves plain-Enter/Ctrl+Enter to the action it should trigger, honoring disabled state. */
const resolveEnterAction = (
  event: Pick<KeyboardEvent<HTMLTextAreaElement>, "ctrlKey" | "metaKey">,
  actions: TextareaKeyDownActions,
): (() => void) | undefined => {
  const { onSave, onSubmit, isSaveDisabled, isSubmitDisabled } = actions;
  if (event.ctrlKey || event.metaKey) {
    return isSaveDisabled ? undefined : onSave;
  }
  if (onSubmit) {
    return isSubmitDisabled ? undefined : onSubmit;
  }
  return isSaveDisabled ? undefined : onSave;
};

export const createTextareaKeyDownHandler =
  (actions: TextareaKeyDownActions) => (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Escape") {
      actions.onCancel();
      return;
    }
    if (event.key !== "Enter" || event.nativeEvent.isComposing || event.shiftKey) {
      return;
    }
    event.preventDefault();
    resolveEnterAction(event, actions)?.();
  };

export interface EditDerivedState {
  hasAttachmentChanges: boolean;
  hasValidContent: boolean;
  isSaveDisabled: boolean;
  isSubmitDisabled: boolean;
  isAttachDisabled: boolean;
}

export interface TextAttachmentEditState {
  retained: TextAttachmentPart[];
  pending: EditPendingTextFile[];
  canSave: boolean;
}

export interface AudioAttachmentEditState {
  retained: RenderableInputAudioPart[];
  pending: EditPendingAudio[];
  canSave: boolean;
}

/**
 * isModalActive (from useModalActivity()) folds into isSaveDisabled/isSubmitDisabled
 * alongside the existing dirty/validity/saving checks: an editable text
 * attachment sheet (or any other Sheet/Dialog/AlertDialog) open elsewhere in
 * the app means this message edit's save/submit must wait. This follows the
 * app-wide modal-exclusivity contract (see ModalActivityProvider): a narrower
 * "editing active" signal scoped to just this editor was considered and
 * rejected in favor of one shared exclusivity source.
 */
export const computeEditDerivedState = (
  message: Message,
  editedContent: string,
  retainedImages: RenderableImagePart[],
  pendingImages: EditPendingImage[],
  isSaving: boolean,
  attachmentsCanSave: boolean,
  hasOnSubmit: boolean,
  textAttachments: TextAttachmentEditState,
  isModalActive: boolean,
  audioAttachments: AudioAttachmentEditState,
  attachmentOrder: readonly EditAttachmentOrderEntry[] = [],
): EditDerivedState => {
  const sourceImages = message.parts.filter((part): part is RenderableImagePart => part.type === "image");
  const sourceAudios = message.parts.filter((part): part is RenderableInputAudioPart => part.type === "input_audio");
  const sourceTextAttachments = message.parts.filter(
    (part): part is TextAttachmentPart => part.type === "text_attachment",
  );
  const hasImageChanges = pendingImages.length > 0 || !haveSameImageParts(sourceImages, retainedImages);
  const hasAudioChanges =
    audioAttachments.pending.length > 0 || !haveSameAudioParts(sourceAudios, audioAttachments.retained);
  const hasTextAttachmentChanges =
    textAttachments.pending.length > 0 || !haveSameTextAttachmentParts(sourceTextAttachments, textAttachments.retained);
  const hasAttachmentChanges = hasImageChanges || hasAudioChanges || hasTextAttachmentChanges;
  const sourceOrder = createSourceEditAttachmentOrder(message);
  const hasOrderChanges =
    attachmentOrder.length !== sourceOrder.length ||
    attachmentOrder.some(
      (entry, index) => entry.key !== sourceOrder[index]?.key || entry.kind !== sourceOrder[index]?.kind,
    );
  const hasAttachmentChangesWithOrder = hasAttachmentChanges || hasOrderChanges;
  const hasChanges = editedContent !== extractDisplayText(message) || hasAttachmentChangesWithOrder;
  const attachmentCount =
    retainedImages.length +
    pendingImages.length +
    audioAttachments.retained.length +
    audioAttachments.pending.length +
    textAttachments.retained.length +
    textAttachments.pending.length;
  const hasValidContent = editedContent.trim().length > 0 || attachmentCount > 0;
  const isSaveDisabled =
    !hasChanges ||
    !hasValidContent ||
    isSaving ||
    !attachmentsCanSave ||
    !textAttachments.canSave ||
    !audioAttachments.canSave ||
    isModalActive;
  const submitPolicy = getEditSubmitPolicy(message.role, hasAttachmentChangesWithOrder);
  const isSubmitDisabled = isSaveDisabled || !hasOnSubmit || !submitPolicy.allowed;
  const imageCount = retainedImages.length + pendingImages.length;
  const audioCount = audioAttachments.retained.length + audioAttachments.pending.length;
  const isAttachDisabled = isSaving || (imageCount >= MAX_IMAGE_ATTACHMENTS && audioCount >= AUDIO_MAX_PER_MESSAGE);

  return {
    hasAttachmentChanges: hasAttachmentChangesWithOrder,
    hasValidContent,
    isSaveDisabled,
    isSubmitDisabled,
    isAttachDisabled,
  };
};
