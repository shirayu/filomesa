import { downloadBlob } from "@/lib/downloadFile";
import { CHAT_EXPORT_SCOPE, type ChatExportScope } from "@/types/api/contracts.gen";
import type { ChatExportFormat } from "@/types/api/types.gen";
import type { MessageId, SessionId } from "@/types/semantic-types.gen";
import { buildChatZipFilename } from "../chatExportFilename";
import { chatSessionService } from "../sessions/chatSessionService";

export const downloadZipExport = async (
  sessionId: SessionId,
  format: ChatExportFormat,
  exportScope: ChatExportScope,
  activeMessageId: MessageId | null,
): Promise<number> => {
  if (exportScope === CHAT_EXPORT_SCOPE.ACTIVE_PATH && !activeMessageId) {
    throw new Error("Active export path requires a selected message");
  }
  const zipExport = await chatSessionService.exportChatSessionZip(
    sessionId,
    format,
    exportScope === CHAT_EXPORT_SCOPE.ACTIVE_PATH ? activeMessageId : null,
  );
  downloadBlob(zipExport.blob, buildChatZipFilename(), "application/zip");
  return zipExport.skippedMediaCount;
};

export const downloadServerTomlExport = async (
  sessionId: SessionId,
  exportScope: ChatExportScope,
  activeMessageId: MessageId | null,
  timestamp: string,
): Promise<void> => {
  if (exportScope === CHAT_EXPORT_SCOPE.ACTIVE_PATH && !activeMessageId) {
    throw new Error("Active export path requires a selected message");
  }
  const tomlContent = await chatSessionService.exportChatSessionToml(
    sessionId,
    exportScope === CHAT_EXPORT_SCOPE.ACTIVE_PATH ? activeMessageId : null,
  );
  downloadBlob(tomlContent, `chat-export-${timestamp}.toml`, "application/toml");
};
