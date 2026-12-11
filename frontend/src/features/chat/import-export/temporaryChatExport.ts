import { normalizeApiError } from "@/hooks/api/apiError";
import { downloadBlob } from "@/lib/downloadFile";
import { CHAT_EXPORT_SCOPE, type ChatExportScope } from "@/types/api/contracts.gen";
import type { ChatExportFormat } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import type { MessageId, SessionId } from "@/types/semantic-types.gen";
import { buildChatZipFilename } from "../chatExportFilename";
import { selectActivePathMessages } from "../messages/tree";
import { chatSessionService } from "../sessions/chatSessionService";
import { buildExportTemporaryChatRequest } from "../sessions/savePayload";
import { TemporaryChatExportFailure } from "../sessions/temporaryChatExport";

export type TemporaryExportResolution = {
  canFetchServerExport: boolean;
  skippedMediaCount: number | null;
};

export const resolveTemporaryChatExport = async ({
  messages,
  sessionId,
  preferredTitle,
  exportFormat,
  exportScope,
  includeMedia,
  canFetchServerExport,
  activeMessageId,
  timestamp,
  onSkippedMedia,
}: {
  messages: Message[];
  sessionId: SessionId | null;
  preferredTitle: string | null | undefined;
  exportFormat: ChatExportFormat;
  exportScope: ChatExportScope;
  includeMedia: boolean;
  canFetchServerExport: boolean;
  activeMessageId: MessageId | null;
  timestamp: string;
  onSkippedMedia: () => void;
}): Promise<TemporaryExportResolution> => {
  if (sessionId !== null || !canFetchServerExport) {
    return { canFetchServerExport, skippedMediaCount: null };
  }

  const scopedMessages =
    exportScope === CHAT_EXPORT_SCOPE.ACTIVE_PATH
      ? (() => {
          if (!activeMessageId) {
            throw new Error("Active export path requires a selected message");
          }
          return selectActivePathMessages(messages, activeMessageId);
        })()
      : messages;
  try {
    const exportResult = await chatSessionService.exportTemporaryChat(
      buildExportTemporaryChatRequest(scopedMessages, preferredTitle),
      exportFormat,
      includeMedia,
    );
    const filename = includeMedia ? buildChatZipFilename() : `chat-export-${timestamp}.${exportFormat}`;
    downloadBlob(exportResult.blob, filename, exportResult.mimeType);
    if (includeMedia && exportResult.skippedMediaCount > 0) {
      onSkippedMedia();
    }
    return { canFetchServerExport: true, skippedMediaCount: exportResult.skippedMediaCount };
  } catch (error) {
    const status = normalizeApiError(error).status;
    const isTransientStatus =
      status === 401 ||
      status === 408 ||
      status === 429 ||
      (typeof status === "number" && status >= 500 && status <= 599);
    const isTransientRequestFailure =
      error instanceof TemporaryChatExportFailure && (error.kind === "deadline" || error.kind === "network");
    if (!isTransientStatus && !isTransientRequestFailure) {
      throw error;
    }
    return { canFetchServerExport: false, skippedMediaCount: null };
  }
};
