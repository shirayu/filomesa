import { isZipImportFile } from "@/features/chat/import-export/chatImportFile";
import type { ImportedChatPortableDocument } from "@/features/chat/import-export/chatImportParser";
import { parseChatImportFile } from "@/features/chat/import-export/chatImportParser";
import type { AttachmentInputItem } from "./attachmentIngestion";

interface ChatExportDropTarget {
  onItems: (items: readonly AttachmentInputItem[]) => void;
  onChatExportFile?: (file: File, data: ImportedChatPortableDocument) => void;
  onChatZipFile?: (file: File) => void;
}

const isChatExportCandidate = (
  items: readonly AttachmentInputItem[],
): items is readonly [{ kind: "file"; file: File }] => {
  if (items.length !== 1 || items[0].kind !== "file") return false;
  const file = items[0].file;
  const ext = file.name.split(".").pop()?.toLowerCase();
  return ext === "toml" || ext === "json" || isZipImportFile(file);
};

export const handleChatExportCandidateDrop = (
  target: ChatExportDropTarget,
  items: readonly AttachmentInputItem[],
): boolean => {
  if (!isChatExportCandidate(items)) return false;
  const file = items[0].file;
  if (isZipImportFile(file)) {
    target.onChatZipFile?.(file);
    return Boolean(target.onChatZipFile);
  }
  if (!target.onChatExportFile) return false;
  void parseChatImportFile(file)
    .then((data) => target.onChatExportFile?.(file, data))
    .catch(() => {
      target.onItems(items);
    });
  return true;
};
