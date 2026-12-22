import { describe, expect, it } from "vitest";
import type { StreamAutomationRuntime } from "@/features/chat/automation/streamRuntime";
import { EMPTY_DISPATCH_RESULT } from "@/features/chat/automation/streamRuntime.types";
import type { AutomationTriggerEvent } from "@/features/chat/automation/types";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import type { ChatParams } from "@/types/chat";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { createChunkProcessedHandler } from "./useChatStreaming.streamExecution.helpers";

const setup = (chatParams: ChatParams) => {
  const events: AutomationTriggerEvent[] = [];
  const runtime: StreamAutomationRuntime = {
    dispatch: async (event: AutomationTriggerEvent) => {
      events.push(event);
      return EMPTY_DISPATCH_RESULT;
    },
    awaitIdle: async () => {},
    cleanup: () => {},
    stop: () => {},
  };
  const handler = createChunkProcessedHandler(
    { current: runtime },
    { hasAutomationWorkflows: true, hasStreamChunkWorkflows: true, hasStreamFinishedWorkflows: false },
    {
      selectedModel: trustedWireModelId("m"),
      chatParams,
      chatPromptConfig: null,
      assistantMessageId: buildMessageId("assistant-1"),
    },
  );
  if (!handler) throw new Error("handler expected");
  const send = (sequence: number, accumulatedContent: string) =>
    handler({
      sequence,
      contentDelta: null,
      reasoningDelta: null,
      accumulatedContent,
      accumulatedReasoning: "",
      finishReason: null,
    });
  const structured = (index: number) => {
    const event = events[index];
    if (event?.trigger !== "trigger.chat.stream_chunk_received") throw new Error("unexpected trigger");
    return event.event.stream.structured_output;
  };
  return { send, structured };
};

describe("createChunkProcessedHandler structured_output", () => {
  it("distinguishes provisional and final state, and stays latest when chunks are skipped", async () => {
    const { send, structured } = setup({ response_format: { type: "json_object" } });

    await send(1, '{"a":1,"b":');
    await send(2, '{"a":1,"b":');
    await send(5, '{"a":1,"b":2}');

    expect(structured(0)).toMatchObject({ status: "partial", snapshot: { a: 1 }, value: null });
    expect(structured(1)).toEqual(structured(0));
    expect(structured(2)).toMatchObject({ status: "complete", value: { a: 1, b: 2 }, snapshot: null });
  });

  it("omits the projection when the request is not structured", async () => {
    const { send, structured } = setup({});
    await send(1, '{"a":1}');
    expect(structured(0)).toBeNull();
  });
});
