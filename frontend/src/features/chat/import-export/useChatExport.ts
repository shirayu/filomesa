import { useCallback, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { useAuth } from "@/hooks/auth/useAuth";
import { useNotificationActions } from "@/hooks/useNotifications";
import { useSettingMutations } from "@/hooks/useSettingMutations";
import { useUserSetting } from "@/hooks/useUserSetting";
import { downloadBlob } from "@/lib/downloadFile";
import { AUTH_STATUS, CHAT_EXPORT_SCOPE, type ChatExportScope } from "@/types/api/contracts.gen";
import type { ChatExportFormat } from "@/types/api/types.gen";
import { zChatExportFormat, zChatExportScope } from "@/types/api/zod.gen";
import type { Message } from "@/types/chat";
import type { MessageId, SessionId } from "@/types/semantic-types.gen";
import { buildChatZipFilename } from "../chatExportFilename";
import { selectActivePathMessages } from "../messages/tree";
import { chatSessionService } from "../sessions/chatSessionService";
import { downloadServerTomlExport, downloadZipExport } from "./chatExportServerDownloads";
import { buildChatExportZip } from "./chatExportZip";
import { resolveTemporaryChatExport } from "./temporaryChatExport";
import { buildFallbackExportData, type ExportDocument, type ExportMessage } from "./useChatExportFallback";

const buildExportTimestamp = (): string =>
  [...new Date().toISOString()]
    .map((char) => (char === ":" || char === "." ? "-" : char))
    .join("")
    .slice(0, 19);

const applyActivePathScope = (exportData: ExportDocument, activeMessageId: MessageId | null): ExportDocument => {
  if (!activeMessageId) {
    throw new Error("Active export path requires a selected message");
  }
  const activePathMessages = selectActivePathMessages<ExportMessage>(exportData.messages, activeMessageId);
  const activePathIdentities = new Set(activePathMessages.map(({ id }) => id));
  return { ...exportData, messages: exportData.messages.filter(({ id }) => activePathIdentities.has(id)) };
};

const notifyFallbackTomlUnavailable = (
  notify: ReturnType<typeof useNotificationActions>["notify"],
  message: string,
): void => {
  notify({ kind: "user-message", level: "warning", source: "chat", message });
};

type ChatExportNotify = ReturnType<typeof useNotificationActions>["notify"];

const tryDownloadSpecializedExport = async (
  sessionId: SessionId | null,
  exportFormat: ChatExportFormat,
  exportScope: ChatExportScope,
  includeMedia: boolean,
  canFetchServerExport: boolean,
  activeMessageId: MessageId | null,
  timestamp: string,
  notify: ChatExportNotify,
  mediaUnavailableWarning: string,
  skippedMediaWarning: string,
): Promise<number | null> => {
  if (includeMedia) {
    if (!canFetchServerExport || sessionId === null) {
      notifyFallbackTomlUnavailable(notify, mediaUnavailableWarning);
      return null;
    }
    const skippedMediaCount = await downloadZipExport(sessionId, exportFormat, exportScope, activeMessageId);
    if (skippedMediaCount > 0) {
      notifyFallbackTomlUnavailable(notify, skippedMediaWarning);
    }
    return skippedMediaCount;
  }
  if (exportFormat !== "toml" || !canFetchServerExport || sessionId === null) {
    return null;
  }
  await downloadServerTomlExport(sessionId, exportScope, activeMessageId, timestamp);
  return 0;
};

const buildJsonExportData = async (
  messages: Message[],
  sessionId: SessionId | null,
  preferredTitle: string | null | undefined,
  canFetchServerExport: boolean,
  exportScope: ChatExportScope,
  activeMessageId: MessageId | null,
): Promise<ExportDocument> => {
  let exportData: ExportDocument;
  if (canFetchServerExport && sessionId !== null) {
    try {
      exportData = await chatSessionService.exportChatSession(sessionId);
    } catch (error) {
      console.error("Failed to fetch chat history for export:", error);
      throw error;
    }
  } else {
    // Use current mounted messages when no session ID, or when the
    // session is expired and re-authenticating an API export would fail.
    exportData = buildFallbackExportData(messages, preferredTitle, sessionId);
  }

  if (exportScope === CHAT_EXPORT_SCOPE.ACTIVE_PATH) {
    exportData = applyActivePathScope(exportData, activeMessageId);
  }
  return exportData;
};

const resolveExportActiveMessageId = async (
  exportScope: ChatExportScope,
  activeMessageId: MessageId | null,
  resolveActiveMessageId: (() => Promise<MessageId>) | undefined,
): Promise<MessageId | null> => {
  if (exportScope !== CHAT_EXPORT_SCOPE.ACTIVE_PATH || activeMessageId !== null || !resolveActiveMessageId) {
    return activeMessageId;
  }
  return resolveActiveMessageId();
};

const assertPersistedExportCanUseServer = (
  sessionId: SessionId | null,
  messages: Message[],
  canFetchServerExport: boolean,
): void => {
  if (sessionId !== null && !canFetchServerExport && messages.length === 0) {
    throw new Error("Saved chat export requires an authenticated session");
  }
};

export const useChatExport = () => {
  const [isExporting, setIsExporting] = useState(false);
  const exportInFlightRef = useRef(false);
  const { t } = useTranslation();
  const { notify } = useNotificationActions();
  const { authStatus } = useAuth();
  const { setting } = useUserSetting();
  const { updateChatSetting } = useSettingMutations();
  const exportSettings = setting.settings.chat.export;
  const exportFormat = zChatExportFormat.catch("toml").parse(exportSettings.chat_export_format);
  const exportScope = zChatExportScope.catch(CHAT_EXPORT_SCOPE.FULL_TREE).parse(exportSettings.chat_export_scope);
  const includeMedia = exportSettings.chat_export_include_media ?? false;

  const handleFormatChange = useCallback(
    async (format: ChatExportFormat) => {
      await updateChatSetting({ export: { ...exportSettings, chat_export_format: format } });
    },
    [updateChatSetting, exportSettings],
  );

  const handleScopeChange = useCallback(
    async (scope: ChatExportScope) => {
      await updateChatSetting({ export: { ...exportSettings, chat_export_scope: scope } });
    },
    [updateChatSetting, exportSettings],
  );

  const handleIncludeMediaChange = useCallback(
    async (value: boolean) => {
      await updateChatSetting({ export: { ...exportSettings, chat_export_include_media: value } });
    },
    [updateChatSetting, exportSettings],
  );

  const runExport = useCallback(
    async (
      messages: Message[],
      sessionId: SessionId | null,
      preferredTitle?: string | null,
      activeMessageId: MessageId | null = null,
      resolveActiveMessageId?: () => Promise<MessageId>,
    ): Promise<number | undefined> => {
      if ((messages.length === 0 && sessionId === null) || exportInFlightRef.current) return undefined;
      exportInFlightRef.current = true;
      setIsExporting(true);

      try {
        const timestamp = buildExportTimestamp();
        let canFetchServerExport = authStatus !== AUTH_STATUS.EXPIRED;
        assertPersistedExportCanUseServer(sessionId, messages, canFetchServerExport);
        const resolvedActiveMessageId = await resolveExportActiveMessageId(
          exportScope,
          activeMessageId,
          resolveActiveMessageId,
        );
        const fallbackTomlWarning = t("chat.actions.exportFallbackTomlUnavailable");

        const temporaryExportResolution = await resolveTemporaryChatExport({
          messages,
          sessionId,
          preferredTitle,
          exportFormat,
          exportScope,
          includeMedia,
          canFetchServerExport,
          activeMessageId: resolvedActiveMessageId,
          timestamp,
          onSkippedMedia: () => notifyFallbackTomlUnavailable(notify, t("chat.actions.exportSkippedMedia")),
        });
        canFetchServerExport = temporaryExportResolution.canFetchServerExport;
        if (temporaryExportResolution.skippedMediaCount !== null) {
          return temporaryExportResolution.skippedMediaCount;
        }

        const specializedExportResult = await tryDownloadSpecializedExport(
          sessionId,
          exportFormat,
          exportScope,
          includeMedia,
          canFetchServerExport,
          resolvedActiveMessageId,
          timestamp,
          notify,
          t("chat.actions.exportFallbackMediaUnavailable"),
          t("chat.actions.exportSkippedMedia"),
        );
        if (specializedExportResult !== null) {
          return specializedExportResult;
        }

        const exportData = await buildJsonExportData(
          messages,
          sessionId,
          preferredTitle,
          canFetchServerExport,
          exportScope,
          resolvedActiveMessageId,
        );

        if (exportFormat === "toml" && !canFetchServerExport && !includeMedia) {
          notifyFallbackTomlUnavailable(notify, fallbackTomlWarning);
        }

        const content = JSON.stringify(exportData, null, 2);
        if (includeMedia) {
          downloadBlob(buildChatExportZip("chat.json", content), buildChatZipFilename(), "application/zip");
          return 0;
        }
        downloadBlob(content, `chat-export-${timestamp}.json`, "application/json");
        return 0;
      } finally {
        exportInFlightRef.current = false;
        setIsExporting(false);
      }
    },
    // biome-ignore lint/nursery/useReactCompiler: Biome 2.6.11 misreads the dependencies of a callback that contains try/finally
    [authStatus, exportFormat, exportScope, includeMedia, notify, t],
  );

  const exportChat = useCallback(
    async (
      messages: Message[],
      sessionId: SessionId | null,
      preferredTitle?: string | null,
      activeMessageId: MessageId | null = null,
    ): Promise<void> => {
      await runExport(messages, sessionId, preferredTitle, activeMessageId);
    },
    [runExport],
  );

  const exportPersistedChatSession = useCallback(
    (sessionId: SessionId): Promise<number | undefined> => {
      const resolveActiveMessageId =
        exportScope === CHAT_EXPORT_SCOPE.ACTIVE_PATH
          ? async (): Promise<MessageId> => {
              const history = await chatSessionService.getChatHistory(sessionId);
              const runtimeHistory = history?.runtime_history;
              if (runtimeHistory?.status !== "settled" || runtimeHistory.selection.kind !== "selected-leaf") {
                throw new Error("Active export path requires a settled selected message");
              }
              return runtimeHistory.selection.message_id;
            }
          : undefined;
      return runExport([], sessionId, null, null, resolveActiveMessageId);
    },
    [exportScope, runExport],
  );

  return {
    exportFormat,
    exportScope,
    includeMedia,
    handleFormatChange,
    handleScopeChange,
    handleIncludeMediaChange,
    exportChat,
    exportPersistedChatSession,
    isExporting,
  };
};
