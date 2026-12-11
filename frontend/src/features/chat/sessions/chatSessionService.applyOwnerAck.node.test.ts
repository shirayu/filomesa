import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiResponse } from "@/test/utils/api-response";
import { buildSessionId, buildSettlementGeneration, buildUserId } from "@/test/utils/semantic-type-builders";
import type { RuntimeHistorySettledResponse } from "@/types/api/types.gen";
import { parseSessionRevision } from "@/types/semantic-types.gen";

const mockApiClient = vi.hoisted(() => ({ mock: true }));
vi.mock("@/lib/api-client", () => ({
  apiClient: mockApiClient,
}));
vi.mock("@/types/api/sdk.gen", () => ({
  exportChatSessionApiSessionsSessionIdExportGet: vi.fn(),
  getChatSessionMetadataApiSessionsSessionIdMetadataGet: vi.fn(),
  getRuntimeHistoryApiSessionsSessionIdRuntimeHistoryGet: vi.fn(),
  listWorkflowExecutionLogsApiWorkflowsExecutionsGet: vi.fn(),
}));
vi.mock("./chatSessionEvents", () => ({
  publishChatSessionChanged: vi.fn(),
  publishChatSessionDeleted: vi.fn(),
}));

import {
  getChatSessionMetadataApiSessionsSessionIdMetadataGet,
  getRuntimeHistoryApiSessionsSessionIdRuntimeHistoryGet,
  listWorkflowExecutionLogsApiWorkflowsExecutionsGet,
} from "@/types/api/sdk.gen";
import { resetChatSaveCoordinatorForTest } from "./chatSaveCoordinator";
import { chatSessionService } from "./chatSessionService";
import { resetRuntimeHistoryApplyOwnerForTests } from "./runtimeHistoryApplyOwner";

const sessionMetadataWithRevision = (sessionId: ReturnType<typeof buildSessionId>, revision: number) => ({
  id: sessionId,
  user_id: buildUserId("user-1"),
  title: "Recovered",
  created_at: "2024-01-01T00:00:00Z",
  last_activity: "2024-01-01T00:00:00Z",
  revision: parseSessionRevision(revision),
});

describe("chatSessionService apply-owner ack regression", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    resetChatSaveCoordinatorForTest();
    resetRuntimeHistoryApplyOwnerForTests();
  });

  // Regression: a settled transport response used to be acknowledged unconditionally
  // (`apply: () => ({ accepted: true })`) before any visible-tree commit happened. With no apply
  // owner mounted for this session, the settled payload must not be surfaced as accepted history.
  it("does not surface a settled response as accepted history when no apply owner is registered", async () => {
    const sessionId = buildSessionId("00000000-0000-4000-8000-00000000c004");
    const mockHistory: RuntimeHistorySettledResponse = {
      status: "settled",
      session_id: sessionId,
      revision: parseSessionRevision(1),
      settlement_generation: buildSettlementGeneration(1),
      selection: { kind: "empty" },
      messages: [],
      workflow_history: [],
    };
    vi.mocked(getRuntimeHistoryApiSessionsSessionIdRuntimeHistoryGet).mockResolvedValueOnce(apiResponse(mockHistory));
    vi.mocked(getChatSessionMetadataApiSessionsSessionIdMetadataGet).mockResolvedValueOnce(
      apiResponse(sessionMetadataWithRevision(sessionId, 1)),
    );
    vi.mocked(listWorkflowExecutionLogsApiWorkflowsExecutionsGet).mockResolvedValueOnce(
      apiResponse({ entries: [], next_cursor: null }),
    );

    const result = await chatSessionService.getChatHistory(sessionId);

    expect(result).toBeUndefined();
  });
});
