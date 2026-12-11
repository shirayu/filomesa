import { useCallback, useState } from "react";
import type { ImportedChatPortableDocument } from "@/features/chat/import-export/chatImportParser";

export interface PendingExportDrop {
  kind: "document";
  file: File;
  data: ImportedChatPortableDocument;
}

export interface PendingZipDrop {
  kind: "zip";
  file: File;
}

export type PendingChatImportDrop = PendingExportDrop | PendingZipDrop;

export interface ChatExportDropHandler {
  pendingExportDrop: PendingChatImportDrop | null;
  /** Callback for ImageDropTarget.onChatExportFile; stores the pending drop. */
  handleChatExportFileDrop: (file: File, data: ImportedChatPortableDocument) => void;
  /** Callback for ImageDropTarget.onChatZipFile; stores the pending drop. */
  handleChatZipFileDrop: (file: File) => void;
  clearPendingDrop: () => void;
}

/**
 * Manages state for a chat-session export file that was drag-and-dropped.
 * Stores a pending document or ZIP so the composer can show an import dialog
 * before acting on it.
 */
export const useChatExportDropHandler = (): ChatExportDropHandler => {
  const [pendingExportDrop, setPendingExportDrop] = useState<PendingChatImportDrop | null>(null);

  const handleChatExportFileDrop = useCallback((file: File, data: ImportedChatPortableDocument) => {
    setPendingExportDrop({ kind: "document", file, data });
  }, []);

  const handleChatZipFileDrop = useCallback((file: File) => {
    setPendingExportDrop({ kind: "zip", file });
  }, []);

  const clearPendingDrop = useCallback(() => {
    setPendingExportDrop(null);
  }, []);

  return { pendingExportDrop, handleChatExportFileDrop, handleChatZipFileDrop, clearPendingDrop };
};
