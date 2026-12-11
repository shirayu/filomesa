import { describe, expect, it } from "vitest";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { createUserMessage } from "@/types/chat";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { hasAutoTitleOverrideCandidate } from "./autoTitleOverrideCandidate";

const workflow: WorkflowDefinition = {
  schema_version: 4,
  id: buildWorkflowId("conversation-model-title-override"),
  name: "conversation model title override",
  enabled: true,
  events: [
    {
      id: "title-event",
      trigger: "trigger.chat.before_stream_start",
      when: { "==": [{ var: "event.chat.conversation_model" }, "plamo-3-translate"] },
      steps: [{ type: "step.set.title_override", params: { title_format: "Translated title" } }],
    },
  ],
};

const candidateInput = (conversationModel: string) => ({
  conversationModel: trustedWireModelId(conversationModel),
  messages: [createUserMessage("Hello")],
  prompt: "Generate a title",
  automationWorkflows: [workflow],
  titleGenerationMediaEnabled: false,
  contextMaxChars: 1500,
});

describe("automatic title override candidate", () => {
  it("matches the conversation model even when it differs from the title model", () => {
    expect(hasAutoTitleOverrideCandidate(candidateInput("plamo-3-translate"))).toBe(true);
    expect(hasAutoTitleOverrideCandidate(candidateInput("gpt-4o"))).toBe(false);
  });
});
