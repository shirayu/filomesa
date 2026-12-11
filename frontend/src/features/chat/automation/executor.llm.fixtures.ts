import { vi } from "vitest";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { trustedDurationMilliseconds, trustedWorkflowRunId } from "@/types/semantic-types.gen";
import { WORKFLOW_TRIGGER_TYPE } from "@/types/workflow/contracts.gen";
import type { StepInput } from "./types";

export const createStepInput = (overrides?: Partial<StepInput>): StepInput => ({
  workflow: {
    id: buildWorkflowId("workflow-llm"),
    name: "llm workflow",
    run_id: trustedWorkflowRunId("run-llm-1"),
    trigger: WORKFLOW_TRIGGER_TYPE.CHAT_BEFORE_STREAM_START,
  },
  event: {
    chat: {
      selected_model: "gpt-4o-mini",
      chat_params: {
        temperature: 0.1,
      },
      chat_prompt_config: {
        system_prompt: "keep responses short",
      },
    },
    request: {
      messages: [{ role: "user", text_content: "history", parts: [{ type: "text", text: "history" }] }],
      assistant_message_id: "a1",
      regenerating_source_message_id: null,
      continuation_source_message_id: null,
      has_initial_content: false,
    },
  },
  vars: {
    mode: "strict",
  },
  step_result: null,
  runtime: {
    now: "2026-04-08T00:00:00Z",
    timeout_ms: trustedDurationMilliseconds(100),
    max_tokens_budget: 1000,
    llm_call_budget: 2,
  },
  ...overrides,
});

export const mockChatCompletionsPost = () => vi.fn();
