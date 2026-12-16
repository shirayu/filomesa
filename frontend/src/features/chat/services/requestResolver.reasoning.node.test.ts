import { describe, expect, it } from "vitest";
import { buildBeforeStreamStartTriggerEvent } from "@/features/chat/automation/events";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import { createTestMessage } from "@/features/chat/test-utils";
import { buildMessageId, buildWorkflowId } from "@/test/utils/semantic-type-builders";
import type { ModelCapabilities } from "@/types/api/types.gen";
import type { ChatParams, Message } from "@/types/chat";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { resolveStreamPayload } from "./requestResolver";

const requestSource = { kind: "chat_input", messageId: null, mode: null } as const;
const modelCapabilities: ModelCapabilities = {
  reasoning: "supported",
  reasoning_efforts: ["low", "medium"],
};

const buildRequest = (chatParams: ChatParams, automationWorkflows?: WorkflowDefinition[]) => {
  const latestMessage: Message = {
    ...createTestMessage({ id: "latest-reasoning", role: "user" }),
    parts: [{ type: "text", text: "hello" }],
  };
  const requestMessages = [latestMessage];
  const event = buildBeforeStreamStartTriggerEvent({
    selectedModel: trustedWireModelId("test-model"),
    conversationModel: trustedWireModelId("test-model"),
    chatParams,
    requestMessages,
    assistantMessageId: buildMessageId("assistant-reasoning"),
    requestSource,
  });

  return resolveStreamPayload(
    {
      chatParams,
      modelCapabilities,
      requestMessages,
      requestBuilder: { historyMessages: [], latestMessage },
      automationWorkflows,
    },
    event,
  );
};

describe("resolveStreamPayload reasoning effort capability gate", () => {
  it("omits an unsupported saved default without mutating the source params", async () => {
    const chatParams = { reasoning_effort: "high" } as const;

    const result = await buildRequest(chatParams);

    expect(result.effectiveChatParams).toEqual({});
    expect(chatParams).toEqual({ reasoning_effort: "high" });
  });

  it("omits a workflow override outside the selected model effort list", async () => {
    const workflow: WorkflowDefinition = {
      schema_version: 4,
      id: buildWorkflowId("unsupported-reasoning-effort"),
      name: "unsupported reasoning effort",
      enabled: true,
      execution_priority: 100,
      on_error: "fail",
      events: [
        {
          id: "before-stream-start",
          trigger: "trigger.chat.before_stream_start",
          when: true,
          steps: [{ type: "step.set.chat_params", params: { patch: { reasoning_effort: "high" } } }],
        },
      ],
    };

    const result = await buildRequest({ reasoning_effort: "low" }, [workflow]);

    expect(result.effectiveChatParams).toEqual({});
  });

  it("keeps a supported selected-model effort", async () => {
    const result = await buildRequest({ reasoning_effort: "medium" });

    expect(result.effectiveChatParams).toEqual({ reasoning_effort: "medium" });
  });
});
