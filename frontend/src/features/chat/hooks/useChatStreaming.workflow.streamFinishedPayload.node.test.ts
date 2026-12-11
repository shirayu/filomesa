import type { MutableRefObject } from "react";
import { describe, expect, it, vi } from "vitest";
import type { StreamAutomationRuntime } from "@/features/chat/automation/streamRuntime";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { finalizeStreamAutomationRuntime } from "./useChatStreaming.automation";

describe("useChatStreaming stream_finished payload", () => {
  it("passes partial assistant payload for recoverable stream errors", async () => {
    const dispatch = vi.fn().mockResolvedValue({
      interactions: [],
      composerActions: [],
      debugTrace: [],
      selectedWorkflowIds: [],
    });
    const runtimeRef: MutableRefObject<StreamAutomationRuntime | null> = {
      current: {
        awaitIdle: vi.fn().mockResolvedValue(undefined),
        dispatch,
        cleanup: vi.fn(),
        stop: vi.fn(),
      },
    };

    await finalizeStreamAutomationRuntime(
      runtimeRef,
      {
        hasAutomationWorkflows: true,
        hasStreamChunkWorkflows: false,
        hasStreamFinishedWorkflows: true,
      },
      {
        selectedModel: trustedWireModelId("test-model"),
        chatParams: { temperature: 0.7 },
        chatPromptConfig: null,
        assistantMessageId: buildMessageId("assistant-conflict-workflow"),
        regeneratingSourceMessageId: null,
        continuationSourceMessageId: null,
        finishReason: null,
      },
      {
        finalContent: "partial answer",
        finalReasoning: "",
        streamStatus: "error",
        streamErrorMessage: "revision conflict",
        assistantMessagePayload: {
          id: buildMessageId("assistant-conflict-workflow"),
          role: "assistant",
          text_content: "partial answer",
          parts: [{ type: "text", text: "partial answer" }],
        },
      },
    );

    expect(dispatch).toHaveBeenCalledWith(
      expect.objectContaining({
        event: expect.objectContaining({
          stream: expect.objectContaining({ status: "error", content: "partial answer" }),
          message: expect.objectContaining({
            id: buildMessageId("assistant-conflict-workflow"),
            role: "assistant",
            text_content: "partial answer",
            parts: [{ type: "text", text: "partial answer" }],
          }),
        }),
      }),
    );
  });
});
