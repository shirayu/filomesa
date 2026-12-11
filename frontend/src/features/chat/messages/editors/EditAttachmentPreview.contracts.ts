// *.contracts.ts: props types and resolve*Contracts functions for the sibling component (not a compatibility layer).

import type { EditAttachmentOrderEntry, EditLibraryAttachment } from "@/features/chat/messages/editing";
import type { Message } from "@/types/chat";
import type { TextAttachmentIdentity } from "@/types/semantic-types.gen";
import type { EditAttachmentActions, EditAttachmentState } from "../hooks/useMessageEditAttachments.types";
import type {
  EditAudioAttachmentActions,
  EditAudioAttachmentState,
} from "../hooks/useMessageEditAudioAttachments.types";
import type { EditTextAttachmentActions, EditTextAttachmentState } from "../hooks/useMessageEditTextAttachments.types";

export type EditImageAttachmentPreviewGroup = {
  state: EditAttachmentState;
  actions: Pick<EditAttachmentActions, "removeRetained" | "removePending" | "retryPending">;
};

export type EditAudioAttachmentPreviewGroup = {
  state: EditAudioAttachmentState;
  actions: Pick<EditAudioAttachmentActions, "removeRetained" | "removePending" | "retryPending">;
};

export type EditTextAttachmentPreviewGroup = {
  state: EditTextAttachmentState;
  actions: Pick<EditTextAttachmentActions, "removeRetained" | "removePending" | "editRetained" | "editPending">;
};

export type EditAttachmentPreviewProps = {
  image: EditImageAttachmentPreviewGroup;
  audio: EditAudioAttachmentPreviewGroup;
  text: EditTextAttachmentPreviewGroup;
  source?: {
    message?: Message;
    attachmentOrder?: readonly EditAttachmentOrderEntry[];
  };
  library?: {
    attachments?: readonly EditLibraryAttachment[];
    onRemove?: (clientId: EditLibraryAttachment["clientId"]) => void;
    onReorder?: (fromIndex: number, toIndex: number) => void;
  };
  disabled: boolean;
  textEditor?: {
    initialOpenTextAttachmentKey?: TextAttachmentIdentity | null;
    onDirtyChange?: (isDirty: boolean) => void;
  };
};

export type EditAttachmentReorder = {
  index: number;
  count: number;
  onReorder: (fromIndex: number, toIndex: number) => void;
};

export function resolveEditAttachmentPreviewContracts({ image, audio, text }: EditAttachmentPreviewProps) {
  return {
    resolvedEditAttachments: image.state,
    resolvedEditAttachmentActions: image.actions,
    resolvedEditAudioAttachments: audio.state,
    resolvedEditAudioAttachmentActions: audio.actions,
    resolvedEditTextAttachments: text.state,
    resolvedEditTextAttachmentActions: text.actions,
  };
}
