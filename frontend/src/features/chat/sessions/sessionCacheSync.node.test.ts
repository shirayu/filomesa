import { QueryClient } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import type { ChatMessageResponse } from "@/types/api/types.gen";
import { trustedSessionRevision, trustedSettlementGeneration } from "@/types/semantic-types.gen";
import type { ChatHistoryResponse } from "./chatHistoryQueryTypes";
import { hasLocalCanonicalHistorySync, resetLocalCanonicalHistorySyncForTest } from "./localCanonicalHistorySync";
import { invalidateWorkflowExecutionHistoryCache, syncCanonicalHistoryCache } from "./sessionCacheSync";

const message = (id: string, text: string): ChatMessageResponse => ({
  id: buildMessageId(id),
  role: "user",
  parts: [{ type: "text", text }],
  session_id: buildSessionId("session-1"),
  user_id: buildUserId("user-1"),
  parent_chat_message_id: null,
  created_at: "2024-01-01T00:00:00Z",
});

describe("session cache canonical sync", () => {
  beforeEach(() => {
    resetLocalCanonicalHistorySyncForTest();
  });

  it("replaces chat history messages with saved canonical messages without owning workflow history", () => {
    const queryClient = new QueryClient();
    const existing: ChatHistoryResponse = {
      export_info: { format_version: "3.0", exported_at: "2024-01-01T00:00:00Z" },
      session: {
        id: buildSessionId("session-1"),
        title: "Existing",
        user_id: buildUserId("user-1"),
        created_at: "2024-01-01T00:00:00Z",
        last_activity: "2024-01-01T00:00:00Z",
        revision: trustedSessionRevision(1),
      },
      runtime_history: {
        status: "settled",
        session_id: buildSessionId("session-1"),
        revision: trustedSessionRevision(1),
        settlement_generation: trustedSettlementGeneration(1),
        selection: { kind: "empty" },
        messages: [message("temp-1", "draft")],
        workflow_history: [],
        action_settlement: null,
      },
      workflow_execution_history: { entries: [], next_cursor: "cursor-1" },
    };
    const saved = [message("db-1", "canonical")];
    queryClient.setQueryData(CACHE_KEYS.CHAT_HISTORY(buildSessionId("session-1")), existing);

    syncCanonicalHistoryCache(
      queryClient,
      {
        session: { ...existing.session, title: "Saved" },
        saved_message_count: 1,
        saved_messages: saved,
      },
      buildSessionId("session-1"),
      { markLocalPresentation: true },
    );

    expect(queryClient.getQueryData<ChatHistoryResponse>(CACHE_KEYS.CHAT_HISTORY(buildSessionId("session-1")))).toEqual(
      {
        ...existing,
        session: { ...existing.session, title: "Saved" },
        runtime_history: { ...existing.runtime_history, messages: saved },
        workflow_execution_history: existing.workflow_execution_history,
      },
    );
    expect(
      hasLocalCanonicalHistorySync(buildSessionId("session-1"), {
        revision: trustedSessionRevision(1),
        settlementGeneration: trustedSettlementGeneration(1),
      }),
    ).toBe(true);
  });

  it("invalidates workflow execution history for the saved session through the workflow history owner", () => {
    const queryClient = new QueryClient();
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");

    invalidateWorkflowExecutionHistoryCache(
      queryClient,
      {
        session: {
          id: buildSessionId("session-1"),
          title: null,
          user_id: buildUserId("user-1"),
          created_at: "2024-01-01T00:00:00Z",
          last_activity: "2024-01-01T00:00:00Z",
          revision: trustedSessionRevision(1),
        },
        saved_message_count: 0,
        saved_messages: [],
      },
      undefined,
    );

    expect(invalidateSpy).toHaveBeenCalledWith({
      queryKey: CACHE_KEYS.WORKFLOW_EXECUTION_HISTORY_BASE(buildSessionId("session-1")),
    });
  });

  it("does not replace a newer cached history with an older save response", () => {
    const queryClient = new QueryClient();
    const sessionId = buildSessionId("session-1");
    const existing: ChatHistoryResponse = {
      export_info: { format_version: "3.0", exported_at: "2024-01-01T00:00:00Z" },
      session: {
        id: sessionId,
        title: "Existing",
        user_id: buildUserId("user-1"),
        created_at: "2024-01-01T00:00:00Z",
        last_activity: "2024-01-01T00:00:00Z",
        revision: trustedSessionRevision(2),
      },
      runtime_history: {
        status: "settled",
        session_id: sessionId,
        revision: trustedSessionRevision(2),
        settlement_generation: trustedSettlementGeneration(2),
        selection: { kind: "empty" },
        messages: [message("db-2", "newer")],
        workflow_history: [],
        action_settlement: null,
      },
      workflow_execution_history: { entries: [], next_cursor: null },
    };
    queryClient.setQueryData(CACHE_KEYS.CHAT_HISTORY(sessionId), existing);

    syncCanonicalHistoryCache(
      queryClient,
      {
        session: { ...existing.session, revision: trustedSessionRevision(1) },
        saved_message_count: 1,
        saved_messages: [message("db-1", "older")],
      },
      sessionId,
    );

    expect(queryClient.getQueryData<ChatHistoryResponse>(CACHE_KEYS.CHAT_HISTORY(sessionId))).toEqual(existing);
  });
});
