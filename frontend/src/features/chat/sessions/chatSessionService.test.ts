import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiClient } from "@/lib/api-client";
import { apiResponse } from "@/test/utils/api-response";
import {
  buildMessageId,
  buildSessionId,
  buildSessionRevision,
  buildSettlementGeneration,
  buildUserId,
} from "@/test/utils/semantic-type-builders";
import type {
  ChatPortableDocument,
  ChatSessionListResponse,
  ChatSessionResponse,
  RuntimeHistorySettledResponse,
} from "@/types/api/types.gen";
import { chatSessionService } from "./chatSessionService";

// Mock the API client and SDK functions
const mockApiClient = vi.hoisted(() => ({ mock: true }));
vi.mock("@/lib/api-client", () => ({
  apiClient: mockApiClient,
}));
vi.mock("@/types/api/sdk.gen", () => ({
  listChatSessionsApiSessionsGet: vi.fn(),
  exportChatSessionApiSessionsSessionIdExportGet: vi.fn(),
  getChatSessionMetadataApiSessionsSessionIdMetadataGet: vi.fn(),
  getRuntimeHistoryApiSessionsSessionIdRuntimeHistoryGet: vi.fn(),
  listWorkflowExecutionLogsApiWorkflowsExecutionsGet: vi.fn(),
  deleteChatSessionApiSessionsSessionIdDelete: vi.fn(),
  updateChatSessionTitleApiSessionsSessionIdPatch: vi.fn(),
  saveChatSessionApiSessionsPost: vi.fn(),
  updateChatSessionMessagesApiSessionsSessionIdPut: vi.fn(),
  deleteChatMessageApiSessionsSessionIdMessagesMessageIdDelete: vi.fn(),
  deleteChatBranchApiSessionsSessionIdMessagesBranchesDelete: vi.fn(),
}));
vi.mock("./chatSessionEvents", () => ({
  publishChatSessionChanged: vi.fn(),
  publishChatSessionDeleted: vi.fn(),
}));

import {
  deleteChatBranchApiSessionsSessionIdMessagesBranchesDelete,
  deleteChatMessageApiSessionsSessionIdMessagesMessageIdDelete,
  deleteChatSessionApiSessionsSessionIdDelete,
  exportChatSessionApiSessionsSessionIdExportGet,
  getChatSessionMetadataApiSessionsSessionIdMetadataGet,
  getRuntimeHistoryApiSessionsSessionIdRuntimeHistoryGet,
  listChatSessionsApiSessionsGet,
  listWorkflowExecutionLogsApiWorkflowsExecutionsGet,
  saveChatSessionApiSessionsPost,
  updateChatSessionMessagesApiSessionsSessionIdPut,
  updateChatSessionTitleApiSessionsSessionIdPatch,
} from "@/types/api/sdk.gen";
import { parseSessionRevision, trustedWorkflowRunId } from "@/types/semantic-types.gen";
import { resetChatSaveCoordinatorForTest, seedSessionRevisionForTest } from "./chatSaveCoordinator";
import { publishChatSessionChanged, publishChatSessionDeleted } from "./chatSessionEvents";
import { buildMessage } from "./chatSessionService.test-helpers";
import { registerRuntimeHistoryApplyOwner, resetRuntimeHistoryApplyOwnerForTests } from "./runtimeHistoryApplyOwner";
import { acceptingApply } from "./runtimeReconciliationFacade.test-helpers";

const sessionMetadataWithRevision = (
  sessionId: ReturnType<typeof buildSessionId>,
  revision: number,
): ChatSessionResponse => ({
  id: sessionId,
  user_id: buildUserId("user-1"),
  title: "Recovered",
  created_at: "2024-01-01T00:00:00Z",
  last_activity: "2024-01-01T00:00:00Z",
  revision: parseSessionRevision(revision),
});
const sessionWithTitle = (
  sessionId: ReturnType<typeof buildSessionId>,
  title: string | null,
  revision: number,
): ChatSessionResponse => ({
  id: sessionId,
  user_id: buildUserId("user-1"),
  title,
  created_at: "2024-01-01T00:00:00Z",
  last_activity: "2024-01-01T00:00:00Z",
  revision: buildSessionRevision(revision),
});
describe("chatSessionService", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    resetChatSaveCoordinatorForTest();
    resetRuntimeHistoryApplyOwnerForTests();
  });
  describe("listSessions", () => {
    it("should list chat sessions with pagination params", async () => {
      const mockResponse: ChatSessionListResponse = {
        sessions: [
          {
            id: buildSessionId("session-1"),
            user_id: buildUserId("user-1"),
            title: "Session 1",
            created_at: "2024-01-01T00:00:00Z",
            last_activity: "2024-01-01T00:00:00Z",
            revision: parseSessionRevision(1),
          },
          {
            id: buildSessionId("session-2"),
            user_id: buildUserId("user-1"),
            title: "Session 2",
            created_at: "2024-01-02T00:00:00Z",
            last_activity: "2024-01-02T00:00:00Z",
            revision: parseSessionRevision(1),
          },
        ],
        page: 1,
        limit: 5,
        has_more: false,
        next_page: null,
        total_count: 2,
      };
      vi.mocked(listChatSessionsApiSessionsGet).mockResolvedValueOnce(apiResponse(mockResponse));
      const result = await chatSessionService.listSessions({ page: 1, limit: 5 });
      expect(result).toEqual(mockResponse);
      expect(listChatSessionsApiSessionsGet).toHaveBeenCalledWith({
        client: apiClient,
        query: { page: 1, limit: 5 },
      });
    });
    it("passes query cancellation through to the SDK transport", async () => {
      const signal = new AbortController().signal;
      const mockResponse: ChatSessionListResponse = {
        sessions: [],
        page: 0,
        limit: 10,
        has_more: false,
        next_page: null,
        total_count: 0,
      };
      vi.mocked(listChatSessionsApiSessionsGet).mockResolvedValueOnce(apiResponse(mockResponse));

      await chatSessionService.listSessions({ signal });

      expect(listChatSessionsApiSessionsGet).toHaveBeenCalledWith({
        client: apiClient,
        query: { page: 0 },
        signal,
      });
    });
    it("should handle empty session list", async () => {
      const mockResponse: ChatSessionListResponse = {
        sessions: [],
        page: 0,
        limit: 10,
        has_more: false,
        next_page: null,
        total_count: 0,
      };
      vi.mocked(listChatSessionsApiSessionsGet).mockResolvedValueOnce(apiResponse(mockResponse));
      const result = await chatSessionService.listSessions();
      expect(result).toEqual(mockResponse);
    });
    it("should handle API errors", async () => {
      const error = new Error("API Error");
      vi.mocked(listChatSessionsApiSessionsGet).mockRejectedValueOnce(error);
      await expect(chatSessionService.listSessions()).rejects.toThrow("API Error");
    });
  });
  describe("getChatHistory", () => {
    it("should get chat history for a session", async () => {
      const sessionId = buildSessionId("00000000-0000-4000-8000-00000000c001");
      const workflowRunId = trustedWorkflowRunId("workflow-run-1");
      const mockSession = sessionMetadataWithRevision(sessionId, 7);
      const mockHistory: RuntimeHistorySettledResponse = {
        status: "settled",
        session_id: sessionId,
        revision: parseSessionRevision(7),
        settlement_generation: buildSettlementGeneration(1),
        selection: { kind: "empty" },
        messages: [
          {
            id: buildMessageId("00000000-0000-4000-8000-00000000c101"),
            role: "user",
            parts: [{ type: "text", text: "Hello" }],
            session_id: sessionId,
            user_id: buildUserId("user-1"),
            parent_chat_message_id: null,
            created_at: "2024-01-01T00:00:00Z",
          },
          {
            id: buildMessageId("00000000-0000-4000-8000-00000000c102"),
            role: "assistant",
            parts: [{ type: "text", text: "Hi there!" }],
            session_id: sessionId,
            user_id: buildUserId("user-1"),
            parent_chat_message_id: null,
            created_at: "2024-01-01T00:00:00Z",
          },
        ],
        workflow_history: [],
      };
      vi.mocked(getRuntimeHistoryApiSessionsSessionIdRuntimeHistoryGet).mockResolvedValueOnce(apiResponse(mockHistory));
      vi.mocked(getChatSessionMetadataApiSessionsSessionIdMetadataGet).mockResolvedValueOnce(apiResponse(mockSession));
      vi.mocked(listWorkflowExecutionLogsApiWorkflowsExecutionsGet).mockResolvedValueOnce(
        apiResponse({ entries: [], next_cursor: null }),
      );
      // This test proves the query's response shape, not the reconciliation facade's ack itself; a
      // stub owner that always accepts keeps that separate concern out of scope here.
      registerRuntimeHistoryApplyOwner(sessionId, acceptingApply);
      const result = await chatSessionService.getChatHistory(sessionId, {
        workflowExecutionRunId: workflowRunId,
      });
      expect(result).toEqual({
        export_info: {
          format_version: "5.0",
          exported_at: expect.any(String),
        },
        session: mockSession,
        runtime_history: mockHistory,
        runtime_reconciliation_reason: "route",
        workflow_execution_history: { entries: [], next_cursor: null },
      });
      expect(getRuntimeHistoryApiSessionsSessionIdRuntimeHistoryGet).toHaveBeenCalledWith(
        expect.objectContaining({
          client: apiClient,
          path: { session_id: sessionId },
          signal: expect.any(AbortSignal),
        }),
      );
      expect(listWorkflowExecutionLogsApiWorkflowsExecutionsGet).toHaveBeenCalledWith({
        client: apiClient,
        query: {
          cursor: undefined,
          limit: undefined,
          status: undefined,
          workflow_id: undefined,
          run_id: workflowRunId,
          session_id: sessionId,
        },
      });
    });
    it("should handle non-existent session", async () => {
      const error = new Error("Session not found");
      vi.mocked(getRuntimeHistoryApiSessionsSessionIdRuntimeHistoryGet).mockRejectedValueOnce(error);
      await expect(chatSessionService.getChatHistory(buildSessionId("non-existent"))).rejects.toMatchObject({
        cause: error,
      });
    });
  });
  describe("exportChatSession", () => {
    it("exports portable documents without operational workflow query params", async () => {
      const sessionId = buildSessionId("test-session-id");
      const document: ChatPortableDocument = {
        export_info: { format_version: "5.0", exported_at: "2026-07-26T00:00:00.000Z" },
        session: sessionMetadataWithRevision(sessionId, 3),
        messages: [buildMessage({ id: "message-1" })],
        total_count: 1,
        workflow_execution_history: { entries: [], next_cursor: null },
      };
      vi.mocked(exportChatSessionApiSessionsSessionIdExportGet).mockResolvedValueOnce(apiResponse(document));
      const result = await chatSessionService.exportChatSession(sessionId);
      expect(result).toEqual(document);
      expect(exportChatSessionApiSessionsSessionIdExportGet).toHaveBeenCalledWith({
        client: apiClient,
        path: { session_id: sessionId },
        query: { offset: 0, limit: 100, order: "asc" },
      });
    });
  });
  describe("getChatSessionMetadata", () => {
    it("should get canonical session metadata without history query params", async () => {
      const sessionId = buildSessionId("test-session-id");
      const mockSession = sessionMetadataWithRevision(sessionId, 4);
      vi.mocked(getChatSessionMetadataApiSessionsSessionIdMetadataGet).mockResolvedValueOnce(apiResponse(mockSession));
      const result = await chatSessionService.getChatSessionMetadata(sessionId);
      expect(result).toEqual(mockSession);
      expect(getChatSessionMetadataApiSessionsSessionIdMetadataGet).toHaveBeenCalledWith({
        client: apiClient,
        path: { session_id: sessionId },
      });
      expect(getRuntimeHistoryApiSessionsSessionIdRuntimeHistoryGet).not.toHaveBeenCalled();
    });
  });
  describe("deleteSession", () => {
    it("should delete a chat session", async () => {
      const sessionId = buildSessionId("test-session-id");
      const mockResponse = { success: true };
      seedSessionRevisionForTest(sessionId, 4);
      vi.mocked(deleteChatSessionApiSessionsSessionIdDelete).mockResolvedValueOnce(apiResponse(mockResponse));
      const result = await chatSessionService.deleteSession(sessionId);
      expect(result).toEqual(mockResponse);
      expect(deleteChatSessionApiSessionsSessionIdDelete).toHaveBeenCalledWith({
        client: apiClient,
        path: { session_id: sessionId },
        query: { expected_revision: 4 },
      });
      expect(publishChatSessionDeleted).toHaveBeenCalledWith(sessionId);
    });
    it("should handle deletion errors", async () => {
      const error = new Error("Failed to delete");
      seedSessionRevisionForTest(buildSessionId("test-id"), 1);
      vi.mocked(deleteChatSessionApiSessionsSessionIdDelete).mockRejectedValueOnce(error);
      await expect(chatSessionService.deleteSession(buildSessionId("test-id"))).rejects.toThrow("Failed to delete");
      expect(publishChatSessionDeleted).not.toHaveBeenCalled();
    });
    it("recovers unknown revision from canonical metadata before deleting", async () => {
      const sessionId = buildSessionId("sidebar-session");
      vi.mocked(getChatSessionMetadataApiSessionsSessionIdMetadataGet).mockResolvedValueOnce(
        apiResponse(sessionMetadataWithRevision(sessionId, 6)),
      );
      vi.mocked(deleteChatSessionApiSessionsSessionIdDelete).mockResolvedValueOnce(apiResponse({ success: true }));
      await chatSessionService.deleteSession(sessionId);
      expect(getChatSessionMetadataApiSessionsSessionIdMetadataGet).toHaveBeenCalledWith({
        client: apiClient,
        path: { session_id: sessionId },
      });
      expect(getRuntimeHistoryApiSessionsSessionIdRuntimeHistoryGet).not.toHaveBeenCalled();
      expect(deleteChatSessionApiSessionsSessionIdDelete).toHaveBeenCalledWith({
        client: apiClient,
        path: { session_id: sessionId },
        query: { expected_revision: 6 },
      });
    });
  });
  describe("updateTitle", () => {
    it("should update session title", async () => {
      const sessionId = buildSessionId("test-session-id");
      const newTitle = "Updated Title";
      const mockResponse = { session: sessionWithTitle(sessionId, newTitle, 8) };
      seedSessionRevisionForTest(sessionId, 7);
      vi.mocked(updateChatSessionTitleApiSessionsSessionIdPatch).mockResolvedValueOnce(apiResponse(mockResponse));
      const result = await chatSessionService.updateTitle(sessionId, newTitle);
      expect(result).toEqual(mockResponse);
      expect(updateChatSessionTitleApiSessionsSessionIdPatch).toHaveBeenCalledWith({
        client: apiClient,
        path: { session_id: sessionId },
        body: { title: newTitle, expected_revision: 7 },
      });
      expect(publishChatSessionChanged).toHaveBeenCalledWith(sessionId, "title-updated");
    });
    it("should handle empty title", async () => {
      const sessionId = buildSessionId("test-session-id");
      const emptyTitle = "";
      const mockResponse = { session: sessionWithTitle(sessionId, emptyTitle, 2) };
      seedSessionRevisionForTest(sessionId, 1);
      vi.mocked(updateChatSessionTitleApiSessionsSessionIdPatch).mockResolvedValueOnce(apiResponse(mockResponse));
      const result = await chatSessionService.updateTitle(sessionId, emptyTitle);
      expect(result).toEqual(mockResponse);
    });
    it("should handle special characters in title", async () => {
      const sessionId = buildSessionId("test-session-id");
      const specialTitle = "Title with special chars: <>&\"'";
      const mockResponse = { session: sessionWithTitle(sessionId, specialTitle, 3) };
      seedSessionRevisionForTest(sessionId, 2);
      vi.mocked(updateChatSessionTitleApiSessionsSessionIdPatch).mockResolvedValueOnce(apiResponse(mockResponse));
      const result = await chatSessionService.updateTitle(sessionId, specialTitle);
      expect(result).toEqual(mockResponse);
      expect(updateChatSessionTitleApiSessionsSessionIdPatch).toHaveBeenCalledWith({
        client: apiClient,
        path: { session_id: sessionId },
        body: { title: specialTitle, expected_revision: 2 },
      });
    });
    it("recovers unknown revision from canonical metadata before updating title", async () => {
      const sessionId = buildSessionId("sidebar-session");
      vi.mocked(getChatSessionMetadataApiSessionsSessionIdMetadataGet).mockResolvedValueOnce(
        apiResponse(sessionMetadataWithRevision(sessionId, 11)),
      );
      vi.mocked(updateChatSessionTitleApiSessionsSessionIdPatch).mockResolvedValueOnce(
        apiResponse({ session: sessionWithTitle(sessionId, "Recovered update", 12) }),
      );
      await chatSessionService.updateTitle(sessionId, "Recovered update");
      expect(updateChatSessionTitleApiSessionsSessionIdPatch).toHaveBeenCalledWith({
        client: apiClient,
        path: { session_id: sessionId },
        body: { title: "Recovered update", expected_revision: 11 },
      });
      expect(getRuntimeHistoryApiSessionsSessionIdRuntimeHistoryGet).not.toHaveBeenCalled();
    });
  });
  describe("saveSession", () => {
    it("creates a new session without expected revision", async () => {
      const mockResponse = {
        session: sessionWithTitle(buildSessionId("session-1"), null, 1),
        saved_messages: [],
        saved_message_count: 0,
      };
      vi.mocked(saveChatSessionApiSessionsPost).mockResolvedValueOnce(apiResponse(mockResponse));
      await chatSessionService.saveSession([buildMessage({ id: "msg-1" })], undefined, "New");
      expect(saveChatSessionApiSessionsPost).toHaveBeenCalledWith({
        client: apiClient,
        body: expect.not.objectContaining({
          session_id: expect.anything(),
          expected_revision: expect.anything(),
        }),
      });
    });
    it("updates an existing session with coordinator revision", async () => {
      const sessionId = buildSessionId("session-1");
      const mockResponse = {
        session: sessionWithTitle(sessionId, null, 6),
        saved_messages: [],
        saved_message_count: 0,
      };
      seedSessionRevisionForTest(sessionId, 5);
      vi.mocked(updateChatSessionMessagesApiSessionsSessionIdPut).mockResolvedValueOnce(apiResponse(mockResponse));
      await chatSessionService.saveSession([buildMessage({ id: "msg-1" })], sessionId, "Existing");
      expect(updateChatSessionMessagesApiSessionsSessionIdPut).toHaveBeenCalledWith({
        client: apiClient,
        path: { session_id: sessionId },
        body: expect.objectContaining({
          expected_revision: 5,
        }),
      });
    });
  });
  describe("deleteMessage", () => {
    it("commits returned session revision after deleting a message", async () => {
      const sessionId = buildSessionId("session-1");
      const messageId = buildMessageId("message-1");
      seedSessionRevisionForTest(sessionId, 2);
      vi.mocked(deleteChatMessageApiSessionsSessionIdMessagesMessageIdDelete).mockResolvedValueOnce(
        apiResponse({
          deleted_message_id: messageId,
          deleted_descendant_count: 0,
          session_revision: buildSessionRevision(3),
        }),
      );
      await chatSessionService.deleteMessage(sessionId, buildMessageId(messageId));
      expect(deleteChatMessageApiSessionsSessionIdMessagesMessageIdDelete).toHaveBeenCalledWith({
        client: apiClient,
        path: { session_id: sessionId, message_id: messageId },
        query: { expected_revision: 2 },
      });
    });
  });
  describe("deleteBranch", () => {
    it("sends one target for backend canonical graph deletion and commits the returned revision", async () => {
      const sessionId = buildSessionId("session-1");
      const targetMessageId = buildMessageId("message-1");
      seedSessionRevisionForTest(sessionId, 2);
      vi.mocked(deleteChatBranchApiSessionsSessionIdMessagesBranchesDelete).mockResolvedValueOnce(
        apiResponse({
          deleted_message_ids: [targetMessageId, buildMessageId("message-2")],
          deleted_descendant_count: 0,
          session_revision: buildSessionRevision(3),
        }),
      );
      await chatSessionService.deleteBranch(sessionId, buildMessageId(targetMessageId));
      expect(deleteChatBranchApiSessionsSessionIdMessagesBranchesDelete).toHaveBeenCalledTimes(1);
      expect(deleteChatBranchApiSessionsSessionIdMessagesBranchesDelete).toHaveBeenCalledWith({
        client: apiClient,
        path: { session_id: sessionId },
        body: { target_message_id: targetMessageId, expected_revision: 2 },
      });
      expect(deleteChatMessageApiSessionsSessionIdMessagesMessageIdDelete).not.toHaveBeenCalled();
    });
  });
  describe("persisted mutation gate inventory", () => {
    // Every persisted mutation caller in the inventory must never send a stale
    // revision while the session's gate is closed by a prior cross-tab hint or 409; it must reject
    // outright instead of reaching the SDK call with an unrecovered expected_revision.
    it("rejects updateTitle, deleteSession, updateSession, deleteMessage, and deleteBranch while the gate is closed, without calling their SDK functions", async () => {
      const sessionId = buildSessionId("session-1");
      seedSessionRevisionForTest(sessionId, 2);
      vi.mocked(updateChatSessionTitleApiSessionsSessionIdPatch).mockRejectedValueOnce(
        Object.assign(new Error("conflict"), { error_code: "error.chat.sessionRevisionConflict" }),
      );
      await expect(chatSessionService.updateTitle(sessionId, "first update")).rejects.toThrow("conflict");
      vi.mocked(updateChatSessionTitleApiSessionsSessionIdPatch).mockClear();

      await expect(chatSessionService.updateTitle(sessionId, "second update")).rejects.toThrow(
        "Persisted mutation gate is closed",
      );
      expect(updateChatSessionTitleApiSessionsSessionIdPatch).not.toHaveBeenCalled();

      await expect(chatSessionService.deleteSession(sessionId)).rejects.toThrow("Persisted mutation gate is closed");
      expect(deleteChatSessionApiSessionsSessionIdDelete).not.toHaveBeenCalled();

      await expect(
        chatSessionService.updateSession(
          [buildMessage({ id: "m1", parent_chat_message_id: null, text: "hi" })],
          sessionId,
        ),
      ).rejects.toThrow("Persisted mutation gate is closed");
      expect(updateChatSessionMessagesApiSessionsSessionIdPut).not.toHaveBeenCalled();

      await expect(chatSessionService.deleteMessage(sessionId, buildMessageId("message-1"))).rejects.toThrow(
        "Persisted mutation gate is closed",
      );
      expect(deleteChatMessageApiSessionsSessionIdMessagesMessageIdDelete).not.toHaveBeenCalled();

      await expect(chatSessionService.deleteBranch(sessionId, buildMessageId("message-1"))).rejects.toThrow(
        "Persisted mutation gate is closed",
      );
      expect(deleteChatBranchApiSessionsSessionIdMessagesBranchesDelete).not.toHaveBeenCalled();
    });
  });
});
