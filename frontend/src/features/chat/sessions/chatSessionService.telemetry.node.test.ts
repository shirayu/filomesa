import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiClient } from "@/lib/api-client";
import { apiResponse } from "@/test/utils/api-response";
import { buildSessionId, buildSessionRevision, buildUserId } from "@/test/utils/semantic-type-builders";
import { saveChatSessionApiSessionsPost } from "@/types/api/sdk.gen";
import { parsePartId, trustedDurationMilliseconds } from "@/types/semantic-types.gen";
import { chatSessionService } from "./chatSessionService";
import { buildMessage } from "./chatSessionService.test-helpers";

const saveResponse = apiResponse({
  session: {
    id: buildSessionId("session-1"),
    user_id: buildUserId("user-1"),
    title: null,
    created_at: "2024-01-01T00:00:00Z",
    last_activity: "2024-01-01T00:00:00Z",
    revision: buildSessionRevision(1),
  },
  saved_message_count: 0,
  saved_messages: [],
});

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
  deleteChatMessageApiSessionsSessionIdMessagesMessageIdDelete: vi.fn(),
}));

describe("chatSessionService telemetry save payload", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("drops part telemetry references that do not exist in saved parts", async () => {
    const savedPartId = parsePartId("00000000-0000-4000-8000-000000000101");
    const unknownPartId = parsePartId("00000000-0000-4000-8000-000000000202");
    const message = buildMessage({
      id: "msg-1",
      role: "assistant",
      parts: [{ type: "text", text: "Answer", id: savedPartId }],
      generation_telemetry: {
        started_at: "2026-07-05T10:00:00.000Z",
        completed_at: "2026-07-05T10:00:01.000Z",
        time_to_first_token_ms: trustedDurationMilliseconds(120),
        part_telemetry: {
          [savedPartId]: { source: "answer" },
          [unknownPartId]: { source: "reasoning" },
        },
      },
    });

    vi.mocked(saveChatSessionApiSessionsPost).mockResolvedValueOnce(saveResponse);

    await chatSessionService.saveSession([message]);

    expect(saveChatSessionApiSessionsPost).toHaveBeenCalledWith({
      client: apiClient,
      body: expect.objectContaining({
        messages: [
          expect.objectContaining({
            generation_telemetry: {
              started_at: "2026-07-05T10:00:00.000Z",
              completed_at: "2026-07-05T10:00:01.000Z",
              time_to_first_token_ms: trustedDurationMilliseconds(120),
              part_telemetry: { [savedPartId]: { source: "answer" } },
              transition_telemetry: null,
            },
          }),
        ],
      }),
    });
  });

  it("drops transition telemetry references that do not exist in saved parts", async () => {
    const answerPartId = parsePartId("00000000-0000-4000-8000-000000000301");
    const reasoningPartId = parsePartId("00000000-0000-4000-8000-000000000302");
    const unknownPartId = parsePartId("00000000-0000-4000-8000-000000000303");
    const message = buildMessage({
      id: "msg-1",
      role: "assistant",
      parts: [
        { type: "reasoning", thinking: "Reasoning", id: reasoningPartId },
        { type: "text", text: "Answer", id: answerPartId },
      ],
      generation_telemetry: {
        part_telemetry: { [answerPartId]: { source: "answer" } },
        transition_telemetry: [
          {
            from_part_id: reasoningPartId,
            to_part_id: answerPartId,
            kind: "reasoning_to_answer",
            at: "2026-07-05T10:00:01.000Z",
          },
          {
            from_part_id: unknownPartId,
            to_part_id: answerPartId,
            kind: "reasoning_to_answer",
            at: "2026-07-05T10:00:02.000Z",
          },
        ],
      },
    });

    vi.mocked(saveChatSessionApiSessionsPost).mockResolvedValueOnce(saveResponse);

    await chatSessionService.saveSession([message]);

    expect(saveChatSessionApiSessionsPost).toHaveBeenCalledWith({
      client: apiClient,
      body: expect.objectContaining({
        messages: [
          expect.objectContaining({
            generation_telemetry: expect.objectContaining({
              part_telemetry: { [answerPartId]: { source: "answer" } },
              transition_telemetry: [
                {
                  from_part_id: reasoningPartId,
                  to_part_id: answerPartId,
                  kind: "reasoning_to_answer",
                  at: "2026-07-05T10:00:01.000Z",
                },
              ],
            }),
          }),
        ],
      }),
    });
  });

  it("drops part-level telemetry when saved parts do not expose ids", async () => {
    const unknownPartId = parsePartId("00000000-0000-4000-8000-000000000402");
    const message = buildMessage({
      id: "msg-1",
      role: "assistant",
      parts: [{ type: "text", text: "Answer" }],
      generation_telemetry: {
        started_at: "2026-07-05T10:00:00.000Z",
        part_telemetry: { [unknownPartId]: { source: "answer" } },
        transition_telemetry: [{ from_part_id: unknownPartId, to_part_id: null, kind: "reasoning_to_answer" }],
      },
    });

    vi.mocked(saveChatSessionApiSessionsPost).mockResolvedValueOnce(saveResponse);

    await chatSessionService.saveSession([message]);

    expect(saveChatSessionApiSessionsPost).toHaveBeenCalledWith({
      client: apiClient,
      body: expect.objectContaining({
        messages: [
          expect.objectContaining({
            generation_telemetry: {
              started_at: "2026-07-05T10:00:00.000Z",
              completed_at: null,
              time_to_first_token_ms: null,
              part_telemetry: null,
              transition_telemetry: null,
            },
          }),
        ],
      }),
    });
  });
});
