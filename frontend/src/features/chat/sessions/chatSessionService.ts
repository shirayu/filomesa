import { apiClient } from "@/lib/api-client";
import { CHAT_SESSION_CHANGED_MUTATION } from "@/services/crossTabEvents";
import {
  deleteChatBranchApiSessionsSessionIdMessagesBranchesDelete,
  deleteChatMessageApiSessionsSessionIdMessagesMessageIdDelete,
  deleteChatSessionApiSessionsSessionIdDelete,
  getChatSessionMetadataApiSessionsSessionIdMetadataGet,
  getChatSessionStatisticsApiSessionsSessionIdStatisticsGet,
  getRuntimeHistoryApiSessionsSessionIdRuntimeHistoryGet,
  listChatSessionsApiSessionsGet,
  probeRuntimeHistoryApiSessionsSessionIdRuntimeHistoryProbeGet,
  saveChatSessionApiSessionsPost,
  stopPersistedStreamApiSessionsSessionIdMessagesMessageIdStopPost,
  updateChatSessionMessagesApiSessionsSessionIdPut,
  updateChatSessionTitleApiSessionsSessionIdPatch,
} from "@/types/api/sdk.gen";
import type {
  ChatSessionListResponse,
  ChatSessionResponse,
  ChatSessionSort,
  ChatSessionStatisticsResponse,
  ProbeRuntimeHistoryApiSessionsSessionIdRuntimeHistoryProbeGetResponse,
  StopPending,
  TerminalActionSettlement,
  TerminalSessionDeleted,
} from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import type { ActionId, MessageId, SessionId, SessionRevision, WireModelId } from "@/types/semantic-types.gen";
import {
  commitRevisionFromCreateResponse,
  commitRevisionFromMutationResponse,
  commitRevisionFromMutationResult,
  commitRevisionFromStopSettlement,
  invalidateSessionRevision,
  runPersistedSessionMutation,
} from "./chatSaveCoordinator";
import { publishChatSessionChanged, publishChatSessionDeleted } from "./chatSessionEvents";
import {
  exportChatSessionsZip,
  exportChatSessionToml,
  exportChatSessionZip,
  exportPortableChatDocument,
  getRuntimeBackedChatHistory,
} from "./runtimeHistoryQueries";
import {
  buildCreateChatSessionRequest,
  buildUpdateChatSessionRequest,
  type CreateChatSessionSaveRequest,
  type UpdateChatSessionSaveRequest,
} from "./savePayload";
import { exportTemporaryChat } from "./temporaryChatExport";

const recoverSessionRevision = async (sessionId: SessionId): Promise<SessionRevision | null | undefined> => {
  const session = await chatSessionService.getChatSessionMetadata(sessionId);
  return session?.revision;
};

export const chatSessionService = {
  listSessions: async (
    params: {
      page?: number;
      limit?: number;
      title_query?: string;
      model_id?: WireModelId;
      sort?: ChatSessionSort;
      signal?: AbortSignal;
    } = {},
  ): Promise<ChatSessionListResponse | undefined> => {
    const { page = 0, limit, title_query, model_id, sort, signal } = params;
    const query = {
      page,
      ...(limit === undefined ? {} : { limit }),
      ...(title_query === undefined ? {} : { title_query }),
      ...(model_id === undefined ? {} : { model_id }),
      ...(sort === undefined ? {} : { sort }),
    };
    const response = await listChatSessionsApiSessionsGet({
      client: apiClient,
      query,
      ...(signal ? { signal } : {}),
    });
    return response.data;
  },

  getChatHistory: getRuntimeBackedChatHistory,

  exportChatSession: exportPortableChatDocument,

  exportChatSessionToml,

  exportChatSessionZip,

  exportChatSessionsZip,

  exportTemporaryChat,

  getRuntimeHistory: async (sessionId: SessionId, signal?: AbortSignal) => {
    const response = await getRuntimeHistoryApiSessionsSessionIdRuntimeHistoryGet({
      client: apiClient,
      path: { session_id: sessionId },
      signal,
    });
    return response.data;
  },

  probeRuntimeHistory: async (
    sessionId: SessionId,
    signal?: AbortSignal,
  ): Promise<ProbeRuntimeHistoryApiSessionsSessionIdRuntimeHistoryProbeGetResponse | undefined> => {
    const response = await probeRuntimeHistoryApiSessionsSessionIdRuntimeHistoryProbeGet({
      client: apiClient,
      path: { session_id: sessionId },
      signal,
    });
    return response.data;
  },

  getChatSessionMetadata: async (
    sessionId: SessionId,
    signal?: AbortSignal,
  ): Promise<ChatSessionResponse | undefined> => {
    const response = await getChatSessionMetadataApiSessionsSessionIdMetadataGet({
      client: apiClient,
      path: { session_id: sessionId },
      signal,
    });
    return response.data;
  },

  getSessionStatistics: async (sessionId: SessionId, signal?: AbortSignal): Promise<ChatSessionStatisticsResponse> => {
    const response = await getChatSessionStatisticsApiSessionsSessionIdStatisticsGet({
      client: apiClient,
      path: { session_id: sessionId },
      signal,
    });
    if (!response.data) {
      throw new Error("Failed to fetch session statistics");
    }
    return response.data;
  },

  deleteSession: async (sessionId: SessionId) => {
    return runPersistedSessionMutation(
      sessionId,
      async (expectedRevision) => {
        const response = await deleteChatSessionApiSessionsSessionIdDelete({
          client: apiClient,
          path: { session_id: sessionId },
          query: { expected_revision: expectedRevision },
        });
        publishChatSessionDeleted(sessionId);
        return response.data;
      },
      undefined,
      { recoverRevisionOnUnknown: () => recoverSessionRevision(sessionId) },
    );
  },

  updateTitle: async (sessionId: SessionId, title: string) => {
    return runPersistedSessionMutation(
      sessionId,
      async (expectedRevision) => {
        const response = await updateChatSessionTitleApiSessionsSessionIdPatch({
          client: apiClient,
          path: { session_id: sessionId },
          body: { title, expected_revision: expectedRevision },
        });
        publishChatSessionChanged(sessionId, CHAT_SESSION_CHANGED_MUTATION.TITLE_UPDATED);
        return response.data;
      },
      (result) => commitRevisionFromMutationResponse(result?.session),
      { recoverRevisionOnUnknown: () => recoverSessionRevision(sessionId) },
    );
  },

  saveSession: async (messages: Message[], sessionId?: SessionId, sessionTitle?: string) => {
    if (!sessionId) {
      return chatSessionService.createSession(messages, sessionTitle);
    }
    return chatSessionService.updateSession(messages, sessionId);
  },

  createSession: async (messages: Message[], sessionTitle?: string) => {
    return chatSessionService.saveSessionRequest(buildCreateChatSessionRequest(messages, sessionTitle));
  },

  updateSession: async (messages: Message[], sessionId: SessionId) => {
    return runPersistedSessionMutation(
      sessionId,
      (expectedRevision) =>
        chatSessionService.updateSessionRequest(sessionId, buildUpdateChatSessionRequest(messages, expectedRevision)),
      (result) => commitRevisionFromMutationResponse(result?.session),
      { recoverRevisionOnUnknown: () => recoverSessionRevision(sessionId) },
    );
  },

  saveSessionRequest: async (request: CreateChatSessionSaveRequest) => {
    if ("session_id" in request || "expected_revision" in request) {
      throw new Error("saveSessionRequest only accepts new chat session create requests");
    }
    const response = await saveChatSessionApiSessionsPost({
      client: apiClient,
      body: request,
    });
    if (response.data?.session?.id) {
      commitRevisionFromCreateResponse(response.data.session);
      publishChatSessionChanged(response.data.session.id, CHAT_SESSION_CHANGED_MUTATION.SAVED);
    }
    return response.data;
  },

  updateSessionRequest: async (sessionId: SessionId, request: UpdateChatSessionSaveRequest) => {
    if (request.messages.length === 0) {
      throw new Error("messages are required for existing chat session update");
    }
    const response = await updateChatSessionMessagesApiSessionsSessionIdPut({
      client: apiClient,
      path: { session_id: sessionId },
      body: request,
    });
    if (response.data?.session?.id) {
      commitRevisionFromMutationResponse(response.data.session);
      publishChatSessionChanged(response.data.session.id, CHAT_SESSION_CHANGED_MUTATION.SAVED);
    }
    return response.data;
  },

  deleteMessage: async (sessionId: SessionId, messageId: MessageId) => {
    return runPersistedSessionMutation(
      sessionId,
      async (expectedRevision) => {
        const response = await deleteChatMessageApiSessionsSessionIdMessagesMessageIdDelete({
          client: apiClient,
          path: { session_id: sessionId, message_id: messageId },
          query: { expected_revision: expectedRevision },
        });
        publishChatSessionChanged(sessionId, CHAT_SESSION_CHANGED_MUTATION.MESSAGE_DELETED);
        return response.data;
      },
      (result) => commitRevisionFromMutationResult(sessionId, result?.session_revision),
      { recoverRevisionOnUnknown: () => recoverSessionRevision(sessionId) },
    );
  },

  /**
   * Stop an in-flight persisted stream and wait for its partial content to commit.
   * Only resolves after the backend has committed (or determined there was nothing
   * to persist); see docs/frontend/architecture/chat/streaming.md.
   */
  stopStream: async (
    sessionId: SessionId,
    assistantMessageId: MessageId,
    actionId: ActionId,
  ): Promise<StopPending | TerminalActionSettlement | TerminalSessionDeleted> => {
    const response = await stopPersistedStreamApiSessionsSessionIdMessagesMessageIdStopPost({
      client: apiClient,
      path: { session_id: sessionId, message_id: assistantMessageId },
      body: { action_id: actionId },
    });
    if (!response.data) {
      throw new Error("Stop stream response data is undefined");
    }
    if (isTerminalStopSettlement(response.data)) {
      commitRevisionFromStopSettlement(response.data);
    } else if (response.data.status === "stop-pending" || response.data.status === "terminal-session-deleted") {
      invalidateSessionRevision(sessionId);
    }
    return response.data;
  },

  /**
   * Delete the target's canonical sibling graph as one backend-owned mutation. The frontend
   * supplies no sibling list; the backend removes the complete canonical set and bumps once.
   */
  deleteBranch: async (sessionId: SessionId, targetMessageId: MessageId) => {
    return runPersistedSessionMutation(
      sessionId,
      async (expectedRevision) => {
        const response = await deleteChatBranchApiSessionsSessionIdMessagesBranchesDelete({
          client: apiClient,
          path: { session_id: sessionId },
          body: { target_message_id: targetMessageId, expected_revision: expectedRevision },
        });
        publishChatSessionChanged(sessionId, CHAT_SESSION_CHANGED_MUTATION.MESSAGE_DELETED);
        return response.data;
      },
      (result) => commitRevisionFromMutationResult(sessionId, result?.session_revision),
      { recoverRevisionOnUnknown: () => recoverSessionRevision(sessionId) },
    );
  },
};
const isTerminalStopSettlement = (
  result: StopPending | TerminalActionSettlement | TerminalSessionDeleted,
): result is TerminalActionSettlement => result.status === "terminal-complete";

export type SaveSessionResult = Awaited<ReturnType<typeof chatSessionService.saveSession>>;
