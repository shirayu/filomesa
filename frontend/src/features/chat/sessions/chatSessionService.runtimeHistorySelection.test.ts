import type { RefObject } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiResponse } from "@/test/utils/api-response";
import {
  buildMessageId,
  buildSessionId,
  buildSettlementGeneration,
  buildUserId,
} from "@/test/utils/semantic-type-builders";
import {
  getChatSessionMetadataApiSessionsSessionIdMetadataGet,
  getRuntimeHistoryApiSessionsSessionIdRuntimeHistoryGet,
  listWorkflowExecutionLogsApiWorkflowsExecutionsGet,
} from "@/types/api/sdk.gen";
import type { RuntimeHistorySettledResponse } from "@/types/api/types.gen";
import { type MessageId, parseSessionRevision, type SessionId } from "@/types/semantic-types.gen";
import { syncSessionHistoryState } from "../facade/useChatPageEffects.sessionHistory";
import { chatSessionService } from "./chatSessionService";
import { registerRuntimeHistoryApplyOwner, resetRuntimeHistoryApplyOwnerForTests } from "./runtimeHistoryApplyOwner";
import { acceptingApply } from "./runtimeReconciliationFacade.test-helpers";

const mockApiClient = vi.hoisted(() => ({ mock: true }));
vi.mock("@/lib/api-client", () => ({
  apiClient: mockApiClient,
}));

vi.mock("@/types/api/sdk.gen", () => ({
  getChatSessionMetadataApiSessionsSessionIdMetadataGet: vi.fn(),
  getRuntimeHistoryApiSessionsSessionIdRuntimeHistoryGet: vi.fn(),
  listWorkflowExecutionLogsApiWorkflowsExecutionsGet: vi.fn(),
}));

const sessionMetadataWithRevision = (sessionId: SessionId, revision: number) => ({
  id: sessionId,
  user_id: buildUserId("user-1"),
  title: "Recovered",
  created_at: "2024-01-01T00:00:00Z",
  last_activity: "2024-01-01T00:00:00Z",
  revision: parseSessionRevision(revision),
});

describe("chatSessionService runtime-history selection proof", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    resetRuntimeHistoryApplyOwnerForTests();
  });

  it("carries mutation-completion selected leaf through the service response into page history apply", async () => {
    const sessionId = buildSessionId("00000000-0000-4000-8000-00000000c001");
    const selectedMessageId = buildMessageId("00000000-0000-4000-8000-00000000c103");
    const preservedMessageId = buildMessageId("00000000-0000-4000-8000-00000000c102");
    const mockSession = sessionMetadataWithRevision(sessionId, 8);
    const mockHistory: RuntimeHistorySettledResponse = {
      status: "settled",
      session_id: sessionId,
      revision: parseSessionRevision(8),
      settlement_generation: buildSettlementGeneration(2),
      selection: { kind: "selected-leaf", message_id: selectedMessageId },
      messages: [
        {
          id: buildMessageId("00000000-0000-4000-8000-00000000c101"),
          role: "user",
          parts: [{ type: "text", text: "Question" }],
          session_id: sessionId,
          user_id: buildUserId("user-1"),
          parent_chat_message_id: null,
          created_at: "2024-01-01T00:00:00Z",
        },
        {
          id: preservedMessageId,
          role: "assistant",
          parent_chat_message_id: buildMessageId("00000000-0000-4000-8000-00000000c101"),
          parts: [{ type: "text", text: "Old answer" }],
          session_id: sessionId,
          user_id: buildUserId("user-1"),
          created_at: "2024-01-01T00:00:00Z",
        },
        {
          id: selectedMessageId,
          role: "assistant",
          parent_chat_message_id: buildMessageId("00000000-0000-4000-8000-00000000c101"),
          parts: [{ type: "text", text: "Terminal answer" }],
          session_id: sessionId,
          user_id: buildUserId("user-1"),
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
    if (typeof window !== "undefined") {
      vi.spyOn(window, "requestAnimationFrame").mockImplementation((callback: FrameRequestCallback) => {
        callback(0);
        return 1;
      });
    }

    // This file proves selection carries through the service response into page history apply
    // (syncSessionHistoryState below), not the reconciliation facade's ack itself; a stub owner
    // that always accepts keeps that separate concern out of scope here.
    registerRuntimeHistoryApplyOwner(sessionId, acceptingApply);
    const historyData = await chatSessionService.getChatHistory(sessionId, {
      reconciliationTriggerReason: "mutation-completion",
    });
    const loadChatHistory = vi.fn();
    const preservedActiveMessageIdRef: RefObject<MessageId | null | undefined> = { current: preservedMessageId };

    expect(historyData?.runtime_reconciliation_reason).toBe("mutation-completion");
    expect(historyData?.runtime_history.selection).toEqual({ kind: "selected-leaf", message_id: selectedMessageId });

    syncSessionHistoryState({
      sessionId,
      isTempMode: false,
      isLoading: false,
      historyData,
      clearChat: vi.fn(),
      setCurrentSessionId: vi.fn(),
      loadChatHistory,
      pendingActiveMessageIdAfterDeleteRef: { current: undefined },
      preservedActiveMessageIdRef,
      historyLoadFrameRef: { current: null },
      lastSyncedSessionKeyRef: { current: null },
      crossTabSessionChangeHints: { current: new Map() },
    });

    expect(loadChatHistory).toHaveBeenCalledWith(historyData?.runtime_history.messages, selectedMessageId);
    expect(preservedActiveMessageIdRef.current).toBeUndefined();
  });
});
