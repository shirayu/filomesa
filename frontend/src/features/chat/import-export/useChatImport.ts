import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router";
import { CACHE_KEYS } from "@/constants/cache";
import { ROUTES } from "@/constants/routes.gen";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import { apiClient } from "@/lib/api-client";
import { CHAT_SESSION_CHANGED_MUTATION } from "@/services/crossTabEvents";
import {
  importChatSessionApiSessionsImportPost,
  importChatSessionZipApiSessionsImportZipPost,
  importChatSessionZipTemporaryApiSessionsImportZipTemporaryPost,
} from "@/types/api/sdk.gen";
import type {
  ChatPortableImportRequest,
  ChatSessionResponse,
  TemporaryChatImportResponse,
} from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import { commitRevisionFromCreateResponse } from "../sessions/chatSaveCoordinator";
import { publishChatSessionChanged } from "../sessions/chatSessionEvents";
import { buildCreateChatSessionRequest } from "../sessions/savePayload";
import { isZipImportFile } from "./chatImportFile";
import {
  type ImportedChatPortableDocument,
  materializeTempImportMessages,
  parseChatImportFile,
} from "./chatImportParser";

interface UseChatImportReturn {
  handleImportFromFile: (file: File) => Promise<void>;
  handleImportFromData: (data: ImportedChatPortableDocument) => Promise<void>;
  isImporting: boolean;
}

export interface UseChatImportOptions {
  onSuccess?: (message: string) => void;
  onError?: (error: unknown, fallbackMessage: string) => void;
  destination?: ChatImportDestination;
}

export type ChatImportDestination =
  { kind: "saved" } | { kind: "temporary"; load: (messages: Message[], title: string | null) => void };

export const createTemporaryChatImportDestination = (
  loadMessages: (messages: Message[]) => void,
  setTitle: (title: string | null) => void,
): ChatImportDestination => ({
  kind: "temporary",
  load: (messages, title) => {
    loadMessages(messages);
    setTitle(title);
  },
});

export const useChatImport = (
  onSuccess?: (message: string) => void,
  onError?: (error: unknown, fallbackMessage: string) => void,
  options?: UseChatImportOptions,
): UseChatImportReturn => {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { handleError: defaultHandleError } = useApiErrorHandler("chat");
  const [isImporting, setIsImporting] = useState(false);

  const handleError = onError || defaultHandleError;
  // The page facade supplies this value from the current mode. Each handler invocation
  // keeps the destination captured at its start, even if the page mode changes mid-import.
  const destination: ChatImportDestination = options?.destination ?? { kind: "saved" };

  const completeServerImport = async (session: ChatSessionResponse): Promise<void> => {
    await queryClient.invalidateQueries({ queryKey: CACHE_KEYS.CHAT_SESSIONS });

    const newSessionId = session.id;
    commitRevisionFromCreateResponse(session);
    publishChatSessionChanged(newSessionId, CHAT_SESSION_CHANGED_MUTATION.IMPORTED);
    void navigate(`${ROUTES.CHAT}/${newSessionId}`);

    if (onSuccess) {
      onSuccess("Chat imported successfully");
    }
  };

  const applyTemporaryImport = (response: TemporaryChatImportResponse): void => {
    if (destination.kind !== "temporary") {
      throw new Error("Temporary import response requires a temporary destination");
    }
    destination.load(
      response.messages.map((message) => ({ ...message, isStreaming: false })),
      response.title,
    );
    onSuccess?.("Chat imported successfully");
  };

  const handleImportFromData = async (data: ImportedChatPortableDocument): Promise<void> => {
    try {
      if (destination.kind === "temporary") {
        destination.load(materializeTempImportMessages(data.messages), data.session.title ?? null);
        onSuccess?.("Chat imported successfully");
        return;
      }

      const materializedMessages = materializeTempImportMessages(data.messages);
      const normalizedSaveRequest = buildCreateChatSessionRequest(materializedMessages, data.session.title);
      const body: ChatPortableImportRequest = {
        export_info: data.export_info,
        session: { title: data.session.title },
        messages: normalizedSaveRequest.messages,
      };
      const response = await importChatSessionApiSessionsImportPost({
        client: apiClient,
        body,
      });

      if (response.error || !response.data) {
        throw new Error("Failed to import chat session");
      }

      await completeServerImport(response.data.session);
    } catch (error) {
      handleError(error, "Failed to import chat");
      throw error;
    }
  };

  const handleImportFromZip = async (file: File): Promise<void> => {
    try {
      if (destination.kind === "temporary") {
        const response = await importChatSessionZipTemporaryApiSessionsImportZipTemporaryPost({
          client: apiClient,
          body: { file },
        });

        if (response.error || !response.data) {
          throw new Error("Failed to import chat ZIP into temporary chat");
        }

        applyTemporaryImport(response.data);
        return;
      }

      const response = await importChatSessionZipApiSessionsImportZipPost({
        client: apiClient,
        body: { file },
      });

      if (response.error || !response.data) {
        throw new Error("Failed to import chat session ZIP");
      }

      await completeServerImport(response.data.session);
    } catch (error) {
      handleError(error, "Failed to import chat");
      throw error;
    }
  };

  const handleImportFromFile = async (file: File): Promise<void> => {
    setIsImporting(true);
    try {
      if (isZipImportFile(file)) {
        await handleImportFromZip(file);
        return;
      }

      let data: ImportedChatPortableDocument;
      try {
        data = await parseChatImportFile(file);
      } catch (error) {
        handleError(error, "Failed to import chat");
        throw error;
      }

      await handleImportFromData(data);
    } finally {
      setIsImporting(false);
    }
  };

  return {
    handleImportFromFile,
    handleImportFromData,
    isImporting,
  };
};
