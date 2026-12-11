import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiClient } from "@/lib/api-client";
import { apiResponse } from "@/test/utils/api-response";
import {
  buildActionId,
  buildDurationMilliseconds,
  buildMessageId,
  buildSessionId,
  buildSettlementGeneration,
} from "@/test/utils/semantic-type-builders";
import { stopPersistedStreamApiSessionsSessionIdMessagesMessageIdStopPost } from "@/types/api/sdk.gen";
import { parseSessionRevision } from "@/types/semantic-types.gen";
import {
  resetChatSaveCoordinatorForTest,
  runPersistedSessionMutation,
  seedSessionRevisionForTest,
} from "./chatSaveCoordinator";
import { chatSessionService } from "./chatSessionService";

const mockApiClient = vi.hoisted(() => ({ mock: true }));
vi.mock("@/lib/api-client", () => ({
  apiClient: mockApiClient,
}));

vi.mock("@/types/api/sdk.gen", () => ({
  stopPersistedStreamApiSessionsSessionIdMessagesMessageIdStopPost: vi.fn(),
}));

vi.mock("./chatSessionEvents", () => ({
  publishChatSessionChanged: vi.fn(),
  publishChatSessionDeleted: vi.fn(),
}));

describe("chatSessionService stopStream", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    resetChatSaveCoordinatorForTest();
  });

  it("commits complete stop settlement revision before later persisted mutations", async () => {
    seedSessionRevisionForTest(buildSessionId("session-1"), 2);
    vi.mocked(stopPersistedStreamApiSessionsSessionIdMessagesMessageIdStopPost).mockResolvedValueOnce(
      apiResponse({
        status: "terminal-complete",
        action_id: buildActionId("action-1"),
        action_kind: "send",
        session_id: buildSessionId("session-1"),
        revision: parseSessionRevision(3),
        settlement_generation: buildSettlementGeneration(1),
        selection_kind: "selected-leaf",
        selected_message_id: buildMessageId("assistant-1"),
        terminal_result: { status: "persisted", partial: true },
      }),
    );

    await chatSessionService.stopStream(
      buildSessionId("session-1"),
      buildMessageId("assistant-1"),
      buildActionId("action-1"),
    );

    expect(stopPersistedStreamApiSessionsSessionIdMessagesMessageIdStopPost).toHaveBeenCalledWith({
      client: apiClient,
      path: { session_id: buildSessionId("session-1"), message_id: buildMessageId("assistant-1") },
      body: { action_id: buildActionId("action-1") },
    });
    await expect(
      runPersistedSessionMutation(buildSessionId("session-1"), async (expectedRevision) => expectedRevision),
    ).resolves.toBe(3);
  });

  it("invalidates the session revision when stop returns pending without terminal proof", async () => {
    seedSessionRevisionForTest(buildSessionId("session-1"), 2);
    vi.mocked(stopPersistedStreamApiSessionsSessionIdMessagesMessageIdStopPost).mockResolvedValueOnce(
      apiResponse({
        status: "stop-pending",
        action_id: buildActionId("action-1"),
        retry_deadline_utc: new Date(Date.now() + 1000).toISOString(),
        minimum_retry_after_ms: buildDurationMilliseconds(1000),
      }),
    );

    await chatSessionService.stopStream(
      buildSessionId("session-1"),
      buildMessageId("assistant-1"),
      buildActionId("action-1"),
    );

    await expect(
      runPersistedSessionMutation(buildSessionId("session-1"), async (expectedRevision) => expectedRevision),
    ).rejects.toThrow(`Chat session revision is unknown for ${buildSessionId("session-1")}`);
  });
});
