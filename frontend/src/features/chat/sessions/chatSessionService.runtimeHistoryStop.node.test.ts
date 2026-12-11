import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiClient } from "@/lib/api-client";
import { apiResponse } from "@/test/utils/api-response";
import {
  buildActionId,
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
import { parseSessionRevision } from "@/types/semantic-types.gen";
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

const sessionMetadataWithRevision = (sessionId: ReturnType<typeof buildSessionId>, revision: number) => ({
  id: sessionId,
  user_id: buildUserId("user-1"),
  title: "Recovered",
  created_at: "2024-01-01T00:00:00Z",
  last_activity: "2024-01-01T00:00:00Z",
  revision: parseSessionRevision(revision),
});

describe("chatSessionService runtime-history stop proof", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    resetRuntimeHistoryApplyOwnerForTests();
  });

  it("emits a saved stop partial outcome from runtime-history proof after stop-pending", async () => {
    const sessionId = buildSessionId("00000000-0000-4000-8000-00000000c001");
    const mockSession = sessionMetadataWithRevision(sessionId, 7);
    const onPersistedActionOutcome = vi.fn();
    vi.mocked(getRuntimeHistoryApiSessionsSessionIdRuntimeHistoryGet).mockResolvedValueOnce(
      apiResponse({
        status: "settled",
        session_id: sessionId,
        revision: parseSessionRevision(7),
        settlement_generation: buildSettlementGeneration(2),
        selection: { kind: "selected-leaf", message_id: buildMessageId("00000000-0000-4000-8000-00000000c102") },
        messages: [
          {
            id: buildMessageId("00000000-0000-4000-8000-00000000c102"),
            role: "assistant",
            parts: [{ type: "text", text: "partial" }],
            session_id: sessionId,
            user_id: buildUserId("user-1"),
            parent_chat_message_id: null,
            created_at: "2024-01-01T00:00:00Z",
          },
        ],
        workflow_history: [],
        action_settlement: {
          action_id: buildActionId("00000000-0000-4000-8000-00000000a001"),
          action_kind: "send",
          revision: parseSessionRevision(7),
          settlement_generation: buildSettlementGeneration(2),
          selected_message_id: buildMessageId("00000000-0000-4000-8000-00000000c102"),
          terminal_result: { status: "persisted", partial: true },
        },
      }),
    );
    vi.mocked(getChatSessionMetadataApiSessionsSessionIdMetadataGet).mockResolvedValueOnce(apiResponse(mockSession));
    vi.mocked(listWorkflowExecutionLogsApiWorkflowsExecutionsGet).mockResolvedValueOnce(
      apiResponse({ entries: [], next_cursor: null }),
    );
    // This file proves stop-terminal action-proof outcomes, not the reconciliation facade's ack
    // itself; a stub owner that always accepts keeps that separate concern out of scope here.
    registerRuntimeHistoryApplyOwner(sessionId, acceptingApply);

    await chatSessionService.getChatHistory(sessionId, {
      reconciliationTriggerReason: "stop-complete",
      onPersistedActionOutcome,
    });

    expect(onPersistedActionOutcome).toHaveBeenCalledWith(
      expect.objectContaining({
        status: "saved",
        actionKind: "stop-partial-assistant",
      }),
    );
  });

  it("settles a subscriber for a non-stop reason without action proof", async () => {
    const sessionId = buildSessionId("00000000-0000-4000-8000-00000000c001");
    const mockSession = sessionMetadataWithRevision(sessionId, 7);
    const onPersistedActionOutcome = vi.fn();
    vi.mocked(getRuntimeHistoryApiSessionsSessionIdRuntimeHistoryGet).mockResolvedValueOnce(
      apiResponse({
        status: "settled",
        session_id: sessionId,
        revision: parseSessionRevision(7),
        settlement_generation: buildSettlementGeneration(2),
        selection: { kind: "empty" },
        messages: [],
        workflow_history: [],
        action_settlement: null,
      }),
    );
    vi.mocked(getChatSessionMetadataApiSessionsSessionIdMetadataGet).mockResolvedValueOnce(apiResponse(mockSession));
    vi.mocked(listWorkflowExecutionLogsApiWorkflowsExecutionsGet).mockResolvedValueOnce(
      apiResponse({ entries: [], next_cursor: null }),
    );
    registerRuntimeHistoryApplyOwner(sessionId, acceptingApply);

    await chatSessionService.getChatHistory(sessionId, {
      reconciliationTriggerReason: "mutation-completion",
      onPersistedActionOutcome,
    });

    expect(onPersistedActionOutcome).toHaveBeenCalledWith({ status: "noop", notify: false });
    expect(getRuntimeHistoryApiSessionsSessionIdRuntimeHistoryGet).toHaveBeenCalledWith(
      expect.objectContaining({
        client: apiClient,
        path: { session_id: sessionId },
        signal: expect.any(AbortSignal),
      }),
    );
  });

  it("settles a subscriber once before handing off a terminal runtime failure", async () => {
    const sessionId = buildSessionId("00000000-0000-4000-8000-00000000c003");
    const onPersistedActionOutcome = vi.fn();
    vi.mocked(getRuntimeHistoryApiSessionsSessionIdRuntimeHistoryGet).mockRejectedValueOnce({ status: 404 });
    vi.mocked(getChatSessionMetadataApiSessionsSessionIdMetadataGet).mockResolvedValueOnce(
      apiResponse(sessionMetadataWithRevision(sessionId, 7)),
    );
    vi.mocked(listWorkflowExecutionLogsApiWorkflowsExecutionsGet).mockResolvedValueOnce(
      apiResponse({ entries: [], next_cursor: null }),
    );

    await expect(
      chatSessionService.getChatHistory(sessionId, {
        reconciliationTriggerReason: "visible",
        onPersistedActionOutcome,
      }),
    ).rejects.toThrow("Runtime history reconciliation handed off: session-gone");

    expect(onPersistedActionOutcome).toHaveBeenCalledOnce();
    expect(onPersistedActionOutcome).toHaveBeenCalledWith({ status: "failed", error: { status: 404 } });
  });
});
