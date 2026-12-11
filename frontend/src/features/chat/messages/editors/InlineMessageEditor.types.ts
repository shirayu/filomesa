import type { ImageDropTargetDisplay } from "@/features/chat/attachments/ImageDropProvider";

export type InlineMessageEditorSaveActions = {
  onSave: () => void;
  onSaveWithDescendants?: () => void;
  onSubmit?: () => void;
  onCancel: () => void;
  canKeepDescendants?: boolean;
  showAssistantContinue?: boolean;
  persistedMutationUnavailableReason?: string;
};

export type InlineMessageEditorDrop = {
  display: ImageDropTargetDisplay;
  onFilesSelected: (files: FileList) => void;
};
