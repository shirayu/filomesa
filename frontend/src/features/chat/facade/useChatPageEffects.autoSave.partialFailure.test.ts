import { renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { chatSessionService } from "@/features/chat/sessions/chatSessionService";
import { buildActionId, buildMessageId, buildPartId, buildSessionId } from "@/test/utils/semantic-type-builders";
import { trustedTokenCount } from "@/types/semantic-types.gen";
import { useChatPageEffects } from "./useChatPageEffects";
import {
  buildMessage,
  buildSessionResponse,
  createParams,
  type EffectParams,
  setupDomEffectTestEnv,
  teardownDomEffectTestEnv,
} from "./useChatPageEffects.testUtils";

vi.mock("@/features/chat/sessions/chatSessionService", () => ({
  chatSessionService: {
    saveSession: vi.fn(),
    saveSessionRequest: vi.fn(),
  },
}));

describe("useChatPageEffects - retained partial auto-save", () => {
  beforeEach(() => {
    setupDomEffectTestEnv();
    vi.mocked(chatSessionService.saveSessionRequest).mockResolvedValue({
      session: buildSessionResponse(buildSessionId("session-1"), { title: null }),
      saved_message_count: 3,
      saved_messages: [
        buildMessage("root", null, "user", "root"),
        buildMessage("child1", "root", "assistant", "old assistant"),
        buildMessage("grandchild-db", "child1", "assistant", "new assistant"),
      ],
    });
  });

  afterEach(() => teardownDomEffectTestEnv());

  it.each([
    { generation_result: null },
    {
      generation_result: {
        token_usage: {
          prompt_tokens: trustedTokenCount(11),
          completion_tokens: trustedTokenCount(4),
          total_tokens: trustedTokenCount(15),
        },
        finish_reason: null,
      },
    },
  ])("autosaves retained partial parts with received generation metadata: $generation_result", async (metadata) => {
    const partialAssistant = {
      ...buildMessage("partial-assistant", "root", "assistant", "partial answer"),
      parts: [
        { id: buildPartId("reasoning-part"), type: "reasoning" as const, thinking: "partial reasoning" },
        { id: buildPartId("answer-part"), type: "text" as const, text: "partial answer" },
      ],
      generation_result: metadata.generation_result,
      localPartialFailure: {
        sessionId: buildSessionId("session-marker"),
        actionId: buildActionId("action-marker"),
      },
    };
    const params = createParams({
      currentSessionId: undefined,
      sessionId: undefined,
      allMessages: [buildMessage("root", null, "user", "question"), partialAssistant],
      activeMessageId: buildMessageId("partial-assistant"),
    });
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    rerender({ ...params, isLoading: false, generationFinalizedVersion: 1 });
    await Promise.resolve();
    await Promise.resolve();

    expect(chatSessionService.saveSessionRequest).toHaveBeenCalledWith({
      session_title: null,
      messages: [
        expect.objectContaining({ role: "user", parts: [{ type: "text", text: "question" }] }),
        {
          id: buildMessageId("partial-assistant"),
          parent_chat_message_id: buildMessageId("root"),
          created_at: "2026-02-20T00:00:00Z",
          role: "assistant",
          parts: [
            { id: buildPartId("reasoning-part"), type: "reasoning", thinking: "partial reasoning" },
            { id: buildPartId("answer-part"), type: "text", text: "partial answer" },
          ],
          generation_request: null,
          generation_result: metadata.generation_result,
          generation_telemetry: null,
          continuation_source_message_id: null,
          edited_source_message_id: null,
        },
      ],
    });
    const savePayload = vi.mocked(chatSessionService.saveSessionRequest).mock.calls.at(-1)?.[0];
    expect(savePayload?.messages[1]).not.toHaveProperty("localPartialFailure");
  });
});
