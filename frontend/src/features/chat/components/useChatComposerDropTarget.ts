import { useMemo } from "react";
import type { AttachmentInputItem, DropAvailability } from "@/features/chat/attachments/attachmentIngestion";
import {
  type ImageDropTarget,
  type ImageDropTargetDisplay,
  useImageDropTarget,
} from "@/features/chat/attachments/ImageDropProvider";
import type { ImportedChatPortableDocument } from "@/features/chat/import-export/chatImportParser";
import { useChatExportDropHandler } from "@/features/chat/import-export/useChatExportDropHandler";

interface UseChatComposerDropTargetOptions {
  availability: DropAvailability;
  onItems: (items: readonly AttachmentInputItem[]) => void;
  onImport?: (file: File) => Promise<void>;
  onImportData?: (data: ImportedChatPortableDocument) => Promise<void>;
}

interface ChatComposerDropTargetState {
  pendingExportDrop: ReturnType<typeof useChatExportDropHandler>["pendingExportDrop"];
  clearPendingDrop: () => void;
  display: ImageDropTargetDisplay;
}

export const useChatComposerDropTarget = ({
  availability,
  onItems,
  onImport,
  onImportData,
}: UseChatComposerDropTargetOptions): ChatComposerDropTargetState => {
  const { pendingExportDrop, handleChatExportFileDrop, handleChatZipFileDrop, clearPendingDrop } =
    useChatExportDropHandler();
  const importFileHandler = onImport || onImportData ? handleChatExportFileDrop : undefined;
  const zipFileHandler = onImport ? handleChatZipFileDrop : undefined;
  const dropTarget = useMemo<ImageDropTarget>(
    () => ({
      kind: "composer",
      priority: 0,
      availability,
      onItems,
      onChatExportFile: importFileHandler,
      onChatZipFile: zipFileHandler,
    }),
    [availability, importFileHandler, onItems, zipFileHandler],
  );
  const display = useImageDropTarget(dropTarget);

  return { pendingExportDrop, clearPendingDrop, display };
};
