import { ChatExportDropDialog } from "@/features/chat/import-export/ChatExportDropDialog";
import type { ImportedChatPortableDocument } from "@/features/chat/import-export/chatImportParser";
import type { PendingChatImportDrop } from "@/features/chat/import-export/useChatExportDropHandler";

interface ChatExportDropPromptProps {
  pendingExportDrop: PendingChatImportDrop | null;
  clearPendingDrop: () => void;
  onImport?: (file: File) => Promise<void>;
  onImportData?: (data: ImportedChatPortableDocument) => Promise<void>;
  onAttach?: (file: File) => void;
}

export const ChatExportDropPrompt = ({
  pendingExportDrop,
  clearPendingDrop,
  onImport,
  onImportData,
  onAttach,
}: ChatExportDropPromptProps) => {
  const canImport = pendingExportDrop?.kind === "zip" ? Boolean(onImport) : Boolean(onImport || onImportData);
  if (!pendingExportDrop || !canImport) return null;

  return (
    <ChatExportDropDialog
      open
      onOpenChange={(open) => {
        if (!open) clearPendingDrop();
      }}
      onImport={() => {
        const pending = pendingExportDrop;
        clearPendingDrop();
        if (pending.kind === "document" && onImportData) {
          void onImportData(pending.data);
          return;
        }
        void onImport?.(pending.file);
      }}
      onAttach={
        onAttach
          ? () => {
              const pending = pendingExportDrop;
              clearPendingDrop();
              onAttach(pending.file);
            }
          : undefined
      }
    />
  );
};
