import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiClient } from "@/lib/api-client";
import { apiResponse } from "@/test/utils/api-response";
import {
  buildMediaAssetId,
  buildMessageId,
  buildPartId,
  buildSessionId,
  buildSessionRevision,
  buildUserId,
} from "@/test/utils/semantic-type-builders";
import type { SaveChatSessionResponse } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import { parsePartId, trustedDurationMilliseconds } from "@/types/semantic-types.gen";
import { chatSessionService } from "./chatSessionService";
import { buildMessage, testMessageId } from "./chatSessionService.test-helpers";

// Mock the API client and SDK functions
const mockApiClient = vi.hoisted(() => ({ mock: true }));
vi.mock("@/lib/api-client", () => ({
  apiClient: mockApiClient,
}));
vi.mock("@/types/api/sdk.gen", () => ({
  listChatSessionsApiSessionsGet: vi.fn(),
  exportChatSessionApiSessionsSessionIdExportGet: vi.fn(),
  getRuntimeHistoryApiSessionsSessionIdRuntimeHistoryGet: vi.fn(),
  listWorkflowExecutionLogsApiWorkflowsExecutionsGet: vi.fn(),
  deleteChatSessionApiSessionsSessionIdDelete: vi.fn(),
  updateChatSessionTitleApiSessionsSessionIdPatch: vi.fn(),
  saveChatSessionApiSessionsPost: vi.fn(),
  updateChatSessionMessagesApiSessionsSessionIdPut: vi.fn(),
  deleteChatMessageApiSessionsSessionIdMessagesMessageIdDelete: vi.fn(),
}));
vi.mock("./chatSessionEvents", () => ({
  publishChatSessionChanged: vi.fn(),
  publishChatSessionDeleted: vi.fn(),
}));

import {
  deleteChatMessageApiSessionsSessionIdMessagesMessageIdDelete,
  saveChatSessionApiSessionsPost,
  updateChatSessionMessagesApiSessionsSessionIdPut,
} from "@/types/api/sdk.gen";
import { resetChatSaveCoordinatorForTest, seedSessionRevisionForTest } from "./chatSaveCoordinator";
import { publishChatSessionChanged } from "./chatSessionEvents";

const createSaveResponse = (sessionId = buildSessionId("new-session-id")): SaveChatSessionResponse => ({
  session: {
    id: sessionId,
    title: null,
    user_id: buildUserId("user-1"),
    created_at: "2024-01-01T00:00:00Z",
    last_activity: "2024-01-01T00:00:00Z",
    revision: buildSessionRevision(1),
  },
  saved_message_count: 0,
  saved_messages: [],
});
describe("chatSessionService", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    resetChatSaveCoordinatorForTest();
  });
  describe("saveSession", () => {
    const createMockMessages = (): Message[] => [
      buildMessage({
        id: "msg-1",
        parent_chat_message_id: null,
        created_at: "2024-01-01T00:00:00Z",
        role: "user",
        parts: [{ type: "text", text: "Hello" }],
      }),
      buildMessage({
        id: "msg-2",
        parent_chat_message_id: "msg-1",
        created_at: "2024-01-01T00:01:00Z",
        role: "assistant",
        parts: [{ type: "text", text: "Hi there!" }],
        generation_request: { model: "gpt-4" },
      }),
    ];
    it("should save new session with messages", async () => {
      const messages = createMockMessages();
      const mockResponse = createSaveResponse();
      vi.mocked(saveChatSessionApiSessionsPost).mockResolvedValueOnce(apiResponse(mockResponse));
      const result = await chatSessionService.saveSession(messages);
      expect(result).toEqual(mockResponse);
      expect(saveChatSessionApiSessionsPost).toHaveBeenCalledWith({
        client: apiClient,
        body: {
          session_title: null,
          messages: messages.map((msg) => ({
            id: msg.id ?? null,
            parent_chat_message_id: msg.parent_chat_message_id ?? null,
            created_at: msg.created_at ?? expect.any(String),
            role: msg.role,
            parts: msg.parts,
            generation_request: msg.generation_request ?? null,
            generation_result: msg.generation_result ?? null,
            generation_telemetry: msg.generation_telemetry ?? null,
            continuation_source_message_id: msg.continuation_source_message_id ?? null,
            edited_source_message_id: msg.edited_source_message_id ?? null,
          })),
        },
      });
    });
    it("publishes a changed event after a canonical save response", async () => {
      const messages = createMockMessages();
      const sessionId = buildSessionId("new-session-id");
      vi.mocked(saveChatSessionApiSessionsPost).mockResolvedValueOnce(
        apiResponse({
          session: {
            id: sessionId,
            title: null,
            user_id: buildUserId("user-1"),
            created_at: "2024-01-01T00:00:00Z",
            last_activity: "2024-01-01T00:00:00Z",
            revision: buildSessionRevision(1),
          },
          saved_message_count: 0,
          saved_messages: [],
        }),
      );
      await chatSessionService.saveSession(messages);
      expect(publishChatSessionChanged).toHaveBeenCalledWith(sessionId, "saved");
    });
    it("should update existing session", async () => {
      const messages = createMockMessages();
      const sessionId = buildSessionId("existing-session-id");
      const mockResponse = createSaveResponse(sessionId);
      seedSessionRevisionForTest(buildSessionId(sessionId), 4);
      vi.mocked(updateChatSessionMessagesApiSessionsSessionIdPut).mockResolvedValueOnce(apiResponse(mockResponse));
      const result = await chatSessionService.saveSession(messages, sessionId, "Ignored title");
      expect(result).toEqual(mockResponse);
      expect(updateChatSessionMessagesApiSessionsSessionIdPut).toHaveBeenCalledWith({
        client: apiClient,
        path: { session_id: sessionId },
        body: {
          expected_revision: 4,
          messages: expect.any(Array),
        },
      });
    });
    it("publishes a changed event after an existing session update succeeds", async () => {
      const messages = createMockMessages();
      const sessionId = buildSessionId("existing-session-id");
      seedSessionRevisionForTest(buildSessionId(sessionId), 4);
      vi.mocked(updateChatSessionMessagesApiSessionsSessionIdPut).mockResolvedValueOnce(
        apiResponse({
          session: {
            id: sessionId,
            title: null,
            user_id: buildUserId("user-1"),
            created_at: "2024-01-01T00:00:00Z",
            last_activity: "2024-01-01T00:00:00Z",
            revision: buildSessionRevision(5),
          },
          saved_message_count: 2,
          saved_messages: [],
        }),
      );
      await chatSessionService.saveSession(messages, sessionId);
      expect(publishChatSessionChanged).toHaveBeenCalledWith(sessionId, "saved");
    });
    it("should handle messages without metadata", async () => {
      const messagesWithoutMetadata: Message[] = [
        buildMessage({
          id: "msg-1",
          parent_chat_message_id: null,
          role: "user",
          parts: [{ type: "text", text: "Test" }],
        }),
      ];
      const mockResponse = createSaveResponse();
      vi.mocked(saveChatSessionApiSessionsPost).mockResolvedValueOnce(apiResponse(mockResponse));
      await chatSessionService.saveSession(messagesWithoutMetadata);
      expect(saveChatSessionApiSessionsPost).toHaveBeenCalledWith({
        client: apiClient,
        body: {
          session_title: null,
          messages: [
            {
              id: testMessageId("msg-1"),
              parent_chat_message_id: null,
              created_at: expect.any(String),
              role: "user",
              parts: [{ type: "text", text: "Test" }],
              generation_request: null,
              generation_result: null,
              generation_telemetry: null,
              continuation_source_message_id: null,
              edited_source_message_id: null,
            },
          ],
        },
      });
    });
    it("should preserve reasoning parts when saving", async () => {
      const messagesWithReasoning: Message[] = [
        buildMessage({
          id: "msg-1",
          parent_chat_message_id: null,
          created_at: "2024-01-01T00:00:00Z",
          role: "assistant",
          parts: [
            { type: "text", text: "Final answer" },
            { type: "reasoning", thinking: "Reasoning details" },
          ],
          generation_request: { model: "gpt-4" },
        }),
      ];
      vi.mocked(saveChatSessionApiSessionsPost).mockResolvedValueOnce(apiResponse(createSaveResponse()));
      await chatSessionService.saveSession(messagesWithReasoning);
      expect(saveChatSessionApiSessionsPost).toHaveBeenCalledWith({
        client: apiClient,
        body: {
          session_title: null,
          messages: [
            {
              id: testMessageId("msg-1"),
              parent_chat_message_id: null,
              created_at: "2024-01-01T00:00:00Z",
              role: "assistant",
              parts: [
                { type: "text", text: "Final answer" },
                { type: "reasoning", thinking: "Reasoning details" },
              ],
              generation_request: { model: "gpt-4" },
              generation_result: null,
              generation_telemetry: null,
              continuation_source_message_id: null,
              edited_source_message_id: null,
            },
          ],
        },
      });
    });
    it("should handle empty messages array", async () => {
      const mockResponse = createSaveResponse();
      vi.mocked(saveChatSessionApiSessionsPost).mockResolvedValueOnce(apiResponse(mockResponse));
      await chatSessionService.saveSession([]);
      expect(saveChatSessionApiSessionsPost).toHaveBeenCalledWith({
        client: apiClient,
        body: {
          session_title: null,
          messages: [],
        },
      });
    });
    it("rejects existing-session requests sent through the create request boundary", async () => {
      await expect(
        chatSessionService.saveSessionRequest({
          // @ts-expect-error This intentionally exercises the runtime guard for an update-shaped request.
          session_id: buildSessionId("existing-session-id"),
          session_title: null,
          expected_revision: 4,
          messages: [],
        }),
      ).rejects.toThrow("saveSessionRequest only accepts new chat session create requests");
      expect(updateChatSessionMessagesApiSessionsSessionIdPut).not.toHaveBeenCalled();
    });
    it("rejects existing-session empty saves before sending the update request", async () => {
      seedSessionRevisionForTest(buildSessionId("existing-session-id"), 4);
      await expect(chatSessionService.saveSession([], buildSessionId("existing-session-id"))).rejects.toThrow(
        "messages are required for existing chat session update",
      );
      expect(saveChatSessionApiSessionsPost).not.toHaveBeenCalled();
    });
    it("should include continuation_source_message_id and edited_source_message_id in request body", async () => {
      const messages: Message[] = [
        buildMessage({
          id: "msg-1",
          role: "user",
          continuation_source_message_id: buildMessageId("orig-msg"),
          edited_source_message_id: buildMessageId("src-msg"),
        }),
      ];
      vi.mocked(saveChatSessionApiSessionsPost).mockResolvedValueOnce(apiResponse(createSaveResponse()));
      await chatSessionService.saveSession(messages);
      expect(saveChatSessionApiSessionsPost).toHaveBeenCalledWith(
        expect.objectContaining({
          body: expect.objectContaining({
            messages: [
              expect.objectContaining({
                continuation_source_message_id: buildMessageId("orig-msg"),
                edited_source_message_id: buildMessageId("src-msg"),
              }),
            ],
          }),
        }),
      );
    });
    it("normalizes omitted edited sibling generation metadata to null in request body", async () => {
      const imagePart = {
        id: buildPartId("image-part"),
        type: "image" as const,
        media_type: "image/png",
        media_asset_id: buildMediaAssetId("image-asset"),
      };
      const textAttachmentPart = {
        id: buildPartId("attachment-part"),
        type: "text_attachment" as const,
        filename: "notes.md",
        text: "attached text",
      };
      const editedMessage = buildMessage({
        id: "edited-msg",
        parent_chat_message_id: "parent-msg",
        role: "user",
        parts: [{ type: "text", text: "Edited" }, imagePart, textAttachmentPart],
        generation_request: undefined,
        generation_result: undefined,
        generation_telemetry: undefined,
        edited_source_message_id: buildMessageId("source-msg"),
      });
      vi.mocked(saveChatSessionApiSessionsPost).mockResolvedValueOnce(apiResponse(createSaveResponse()));
      await chatSessionService.saveSession([editedMessage]);
      expect(saveChatSessionApiSessionsPost).toHaveBeenCalledWith({
        client: apiClient,
        body: {
          session_title: null,
          messages: [
            expect.objectContaining({
              id: testMessageId("edited-msg"),
              parent_chat_message_id: testMessageId("parent-msg"),
              role: "user",
              parts: [{ type: "text", text: "Edited" }, imagePart, textAttachmentPart],
              generation_request: null,
              generation_result: null,
              generation_telemetry: null,
              edited_source_message_id: buildMessageId("source-msg"),
            }),
          ],
        },
      });
    });
    it("rebuilds canonical save payloads on retry after a failed save", async () => {
      const validPartId = parsePartId("00000000-0000-4000-8000-000000000701");
      const stalePartId = parsePartId("00000000-0000-4000-8000-000000000702");
      const staleMessage = buildMessage({
        id: "msg-1",
        role: "assistant",
        parts: [
          {
            id: validPartId,
            type: "image",
            media_type: "image/png",
            media_asset_id: buildMediaAssetId("asset-1"),
            display_url: "/stale-display-url",
            full_url: "/stale-full-url",
            download_url: "/stale-download-url",
          },
        ],
        generation_telemetry: {
          time_to_first_token_ms: trustedDurationMilliseconds(42),
          part_telemetry: {
            [validPartId]: { source: "answer" },
            [stalePartId]: { source: "stale" },
          },
          transition_telemetry: [{ from_part_id: stalePartId, to_part_id: validPartId, kind: "reasoning_to_answer" }],
        },
      });
      vi.mocked(updateChatSessionMessagesApiSessionsSessionIdPut)
        .mockRejectedValueOnce(new Error("network error"))
        .mockResolvedValueOnce(apiResponse(createSaveResponse(buildSessionId("session-1"))));
      seedSessionRevisionForTest(buildSessionId("session-1"), 6);
      await expect(chatSessionService.saveSession([staleMessage], buildSessionId("session-1"))).rejects.toThrow(
        "network error",
      );
      await chatSessionService.saveSession([staleMessage], buildSessionId("session-1"));
      const retryCall = vi.mocked(updateChatSessionMessagesApiSessionsSessionIdPut).mock.calls[1]?.[0];
      expect(retryCall.path).toEqual({ session_id: buildSessionId("session-1") });
      const retryBody = retryCall.body;
      expect(retryBody).toEqual({
        expected_revision: 6,
        messages: [
          expect.objectContaining({
            id: testMessageId("msg-1"),
            parts: [
              {
                id: validPartId,
                type: "image",
                media_type: "image/png",
                media_asset_id: buildMediaAssetId("asset-1"),
              },
            ],
            generation_telemetry: expect.objectContaining({
              time_to_first_token_ms: trustedDurationMilliseconds(42),
              part_telemetry: { [validPartId]: { source: "answer" } },
              transition_telemetry: null,
            }),
          }),
        ],
      });
      expect(updateChatSessionMessagesApiSessionsSessionIdPut).toHaveBeenCalledTimes(2);
    });
    it("should add created_at timestamp for messages without it", async () => {
      const messageWithoutTimestamp: Message = buildMessage({
        id: "msg-1",
        parent_chat_message_id: null,
        role: "user",
        parts: [{ type: "text", text: "Test" }],
        created_at: null,
      });
      const mockResponse = createSaveResponse();
      vi.mocked(saveChatSessionApiSessionsPost).mockResolvedValueOnce(apiResponse(mockResponse));
      await chatSessionService.saveSession([messageWithoutTimestamp]);
      expect(saveChatSessionApiSessionsPost).toHaveBeenCalledWith({
        client: apiClient,
        body: expect.objectContaining({
          messages: [
            expect.objectContaining({
              created_at: expect.any(String),
            }),
          ],
        }),
      });
    });
  });
  describe("deleteMessage", () => {
    it("should delete a message from a session", async () => {
      const sessionId = buildSessionId("test-session-id");
      const messageId = buildMessageId("test-message-id");
      const mockResponse = {
        deleted_message_id: messageId,
        deleted_descendant_count: 0,
        session_revision: buildSessionRevision(3),
      };
      seedSessionRevisionForTest(buildSessionId(sessionId), 2);
      vi.mocked(deleteChatMessageApiSessionsSessionIdMessagesMessageIdDelete).mockResolvedValueOnce(
        apiResponse(mockResponse),
      );
      const result = await chatSessionService.deleteMessage(sessionId, messageId);
      expect(result).toEqual(mockResponse);
      expect(deleteChatMessageApiSessionsSessionIdMessagesMessageIdDelete).toHaveBeenCalledWith({
        client: apiClient,
        path: { session_id: sessionId, message_id: messageId },
        query: { expected_revision: 2 },
      });
    });
    it("should handle deletion errors", async () => {
      const error = new Error("Message not found");
      seedSessionRevisionForTest(buildSessionId("session-id"), 1);
      vi.mocked(deleteChatMessageApiSessionsSessionIdMessagesMessageIdDelete).mockRejectedValueOnce(error);
      await expect(
        chatSessionService.deleteMessage(buildSessionId("session-id"), buildMessageId("msg-id")),
      ).rejects.toThrow("Message not found");
    });
  });
});
