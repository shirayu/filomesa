import type { RefObject } from "react";
import type { ImageDropTargetDisplay } from "@/features/chat/attachments/ImageDropProvider";
import type { MediaSelectionReason } from "@/features/chat/attachments/mediaSelection";
import type { BeginAssistantEditContinuationProjectionInput } from "@/features/chat/hooks/useChatState";
import type {
  ContinueMessageCommand,
  EditAttachmentOrderEntry,
  EditLibraryAttachment,
  EditMessageCommand,
  EditMessageResult,
  MessageEditDraft,
} from "@/features/chat/messages/editing";
import type { ChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import type { Message } from "@/types/chat";
import type { TextAttachmentIdentity } from "@/types/semantic-types.gen";
import type { useMessageEditAttachments } from "./useMessageEditAttachments";
import type { useMessageEditAudioAttachments } from "./useMessageEditAudioAttachments";
import type { useMessageEditTextAttachments } from "./useMessageEditTextAttachments";

type EditAttachments = ReturnType<typeof useMessageEditAttachments>;
type EditAudioAttachments = ReturnType<typeof useMessageEditAudioAttachments>;
type EditTextAttachments = ReturnType<typeof useMessageEditTextAttachments>;

export interface MessageEditingState {
  editingMessage: Message | null;
  initialTextAttachmentEditorKey: TextAttachmentIdentity | null;
  editedContent: string;
  canKeepDescendants?: boolean;
  editDraft: MessageEditDraft | null;
  isSavingEdit: boolean;
  isDiscardDialogOpen: boolean;
  editTextareaRef: RefObject<HTMLTextAreaElement | null>;
  editingTargetRef: ((node: HTMLElement | null) => void) | null;
  editAttachments: EditAttachments["state"];
  editAudioAttachments: EditAudioAttachments["state"];
  editTextAttachments: EditTextAttachments["state"];
  editDropDisplay: ImageDropTargetDisplay;
  attachmentOrder?: readonly EditAttachmentOrderEntry[];
  editLibraryAttachments?: readonly EditLibraryAttachment[];
  imageAttachDisabled?: boolean;
  audioAttachDisabled?: boolean;
}

export interface EditContainerBlurEvent {
  currentTarget: HTMLFieldSetElement;
  relatedTarget: EventTarget | null;
}

export interface MessageEditingActions {
  startEdit: (message: Message, options?: { textAttachmentIdentity?: TextAttachmentIdentity }) => void;
  saveEdit: () => Promise<void>;
  saveEditWithDescendants: () => Promise<void>;
  saveEditAndSubmit: () => Promise<void>;
  cancelEdit: () => void;
  confirmDiscard: () => void;
  setIsDiscardDialogOpen: (open: boolean) => void;
  handleEditContainerBlur: (event: EditContainerBlurEvent) => void;
  registerEditFieldset: (node: HTMLFieldSetElement | null) => void;
  setIsAttachMenuOpen: (open: boolean) => void;
  setIsTextAttachmentEditorDirty: (dirty: boolean) => void;
  setEditedContent: (content: string) => void;
  editAttachments: EditAttachments["actions"];
  editAudioAttachments: EditAudioAttachments["actions"];
  editTextAttachments: EditTextAttachments["actions"];
  addLibraryAttachment?: (item: import("@/types/api/types.gen").MediaResponseItem) => boolean;
  getLibraryAttachmentDisabledReason?: (
    item: import("@/types/api/types.gen").MediaResponseItem,
  ) => MediaSelectionReason | null;
  removeLibraryAttachment?: (clientId: import("@/types/local-ids").ClientAttachmentId) => void;
  reorderAttachments?: (fromIndex: number, toIndex: number) => void;
}

export interface UseMessageEditingProps {
  messages: Message[];
  onEditMessage: (command: EditMessageCommand) => Promise<EditMessageResult>;
  onContinue?: (command: ContinueMessageCommand) => void | Promise<void>;
  beginAssistantEditContinuationProjection?: (projection: BeginAssistantEditContinuationProjectionInput) => void;
  clearAssistantEditContinuationProjection?: (operationToken: symbol) => void;
  attachmentCapabilities?: {
    imageAttachDisabled?: boolean;
    audioAttachDisabled?: boolean;
  };
  interactionContext?: {
    boundaryKey?: ChatBoundaryKey;
    isModalActive?: boolean;
    onMessageEditDraftStateChange?: (hasMessageEditDraft: boolean) => void;
  };
}
