import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";

vi.mock("@/types/api/sdk.gen", () => ({
  chatCompletionsApiChatCompletionsPost: vi.fn(),
}));

import { chatCompletionsApiChatCompletionsPost } from "@/types/api/sdk.gen";
import {
  parseSessionId,
  trustedWireModelId,
  trustedWorkflowInteractionId,
  trustedWorkflowRunId,
} from "@/types/semantic-types.gen";

import { resetLlmTaskBudgets } from "./executor";
import {
  createInitialStepInput,
  createWorkflowExecutionStores,
  type DiagnosticStepTrace,
  executeWorkflowEvent,
  executeWorkflowForTriggerEvent,
} from "./runtime.execution";
import type {
  BeforeStreamStartTriggerEvent,
  WorkflowDefinition,
  WorkflowEventDefinition,
  WorkflowUiActionTriggerEvent,
} from "./types";

const workflowModel = trustedWireModelId("workflow-model");
const testBeforeStreamStartChat = {
  selected_model: workflowModel,
  conversation_model: workflowModel,
  chat_params: {},
  chat_prompt_config: null,
};
const makeBeforeStreamStartEvent = (): BeforeStreamStartTriggerEvent => ({
  trigger: "trigger.chat.before_stream_start",
  event: {
    chat: testBeforeStreamStartChat,
    request: {
      messages: [],
      assistant_message_id: "a1",
      regenerating_source_message_id: null,
      continuation_source_message_id: null,
      has_initial_content: false,
      source: { kind: "chat_input", message_id: null, mode: null },
    },
  },
});

const mockedChatCompletionsPost = vi.mocked(chatCompletionsApiChatCompletionsPost);

const createCompletionResponse = (data: unknown) => ({
  data,
  request: new Request("https://example.test/chat-completions"),
  response: new Response(),
});

const makeWorkflow = (id: string): WorkflowDefinition => ({
  schema_version: 4,
  id: buildWorkflowId(id),
  name: id,
  enabled: true,
  execution_priority: 100,
  on_error: "fail",
  events: [],
});

describe("executeWorkflowForTriggerEvent llm_task", () => {
  beforeEach(() => {
    mockedChatCompletionsPost.mockReset();
    resetLlmTaskBudgets();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  describe("fallback_error trace recording", () => {
    it("records ERROR_CONTINUE trace entry when llm_task fails with fallback=continue", async () => {
      mockedChatCompletionsPost.mockRejectedValue({
        detail: "Error code: 404 - no router for requested model",
        error_code: "error.externalApi.openaiError",
        category: "externalApi",
        context: { status_code: 404 },
      });

      const workflowEvent: WorkflowEventDefinition = {
        id: "ev1",
        trigger: "trigger.chat.before_stream_start",
        when: true,
        steps: [
          {
            id: "run-llm",
            type: "step.run.llm_task",
            params: { model: "workflow-model", prompt_template: "hello", fallback: "continue" },
          },
        ],
      };
      const event = makeBeforeStreamStartEvent();

      const result = await executeWorkflowForTriggerEvent({
        workflow: makeWorkflow("wf-fallback-trace"),
        workflowEvent,
        event,
        state: { run_id: trustedWorkflowRunId("r1"), vars: {}, step_result: null },
      });

      const errorEntry = result.debugTrace.find((t) => t.status === "error_continue");
      expect(errorEntry).toBeDefined();
      expect(errorEntry?.step_id).toBe("run-llm");
      expect(errorEntry?.error).toContain("Error code: 404");
    });

    it("records ERROR_STOP_WORKFLOW trace and warning notification when llm_task fails with fallback=stop_workflow", async () => {
      mockedChatCompletionsPost.mockRejectedValue({
        detail: "provider unavailable",
        error_code: "error.provider.notFound",
      });

      const workflowEvent: WorkflowEventDefinition = {
        id: "ev1",
        trigger: "trigger.chat.before_stream_start",
        when: true,
        steps: [
          {
            id: "run-llm",
            type: "step.run.llm_task",
            params: { model: "workflow-model", prompt_template: "hello", fallback: "stop_workflow" },
          },
          {
            id: "after-llm",
            type: "step.set.var",
            params: { name: "after", value: true },
          },
        ],
      };
      const event = makeBeforeStreamStartEvent();

      const result = await executeWorkflowForTriggerEvent({
        workflow: makeWorkflow("wf-fallback-stop-trace"),
        workflowEvent,
        event,
        state: { run_id: trustedWorkflowRunId("r1"), vars: {}, step_result: null },
      });

      expect(result.debugTrace).toEqual(
        expect.arrayContaining([expect.objectContaining({ status: "error_stop_workflow", step_id: "run-llm" })]),
      );
      expect(result.debugTrace).not.toEqual(
        expect.arrayContaining([expect.objectContaining({ step_id: "after-llm" })]),
      );
      expect(result.notifications).toEqual([{ level: "warning", messageKey: "chat.workflow.stoppedAfterStepFailed" }]);
    });
  });

  describe("retry executor", () => {
    const executeBeforeStreamStartWithLlmBudget = async ({
      workflow,
      workflowEvent,
      llmCallBudget,
    }: {
      workflow: WorkflowDefinition;
      workflowEvent: WorkflowEventDefinition;
      llmCallBudget: number;
    }) => {
      const debugTrace: DiagnosticStepTrace[] = [];
      const event = makeBeforeStreamStartEvent();
      const initialInput = createInitialStepInput(event);
      const result = await executeWorkflowEvent(
        workflow,
        workflowEvent,
        {
          ...initialInput,
          runtime: {
            ...initialInput.runtime,
            llm_call_budget: llmCallBudget,
          },
        },
        debugTrace,
        createWorkflowExecutionStores(),
      );
      return {
        debugTrace,
        state: {
          run_id: result.nextInput.workflow.run_id,
          vars: result.nextInput.vars,
          step_result: result.nextInput.step_result,
        },
        notifications: result.notifications,
      };
    };

    it("retries retriable llm_task errors and records the successful attempt", async () => {
      vi.useFakeTimers();
      mockedChatCompletionsPost
        .mockRejectedValueOnce({
          detail: "temporary timeout",
          error_code: "error.externalApi.openaiTimeout",
        })
        .mockRejectedValueOnce({
          detail: "rate limited",
          error_code: "error.externalApi.openaiRateLimit",
        })
        .mockResolvedValueOnce(createCompletionResponse({ choices: [{ message: { content: "retry ok" } }] }));

      const resultPromise = executeBeforeStreamStartWithLlmBudget({
        workflow: makeWorkflow("wf-retry-success"),
        workflowEvent: {
          id: "ev1",
          trigger: "trigger.chat.before_stream_start",
          when: true,
          steps: [
            {
              id: "run-llm",
              type: "step.run.llm_task",
              params: { model: "workflow-model", prompt_template: "hello" },
            },
          ],
        },
        llmCallBudget: 3,
      });

      await vi.advanceTimersByTimeAsync(100);
      await vi.advanceTimersByTimeAsync(200);
      const result = await resultPromise;

      expect(mockedChatCompletionsPost).toHaveBeenCalledTimes(3);
      expect(result.debugTrace).toEqual([
        expect.objectContaining({ status: "error_continue", retriable: true, retry_scheduled: true, attempt: 1 }),
        expect.objectContaining({ status: "error_continue", retriable: true, retry_scheduled: true, attempt: 2 }),
        expect.objectContaining({ status: "applied", attempt: 3 }),
      ]);
      expect(result.state.step_result).toEqual({ result_text: "retry ok" });
    });

    it("retries through the default trigger execution budget", async () => {
      vi.useFakeTimers();
      mockedChatCompletionsPost
        .mockRejectedValueOnce({
          detail: "temporary timeout",
          error_code: "error.externalApi.openaiTimeout",
        })
        .mockRejectedValueOnce({
          detail: "rate limited",
          error_code: "error.externalApi.openaiRateLimit",
        })
        .mockResolvedValueOnce(createCompletionResponse({ choices: [{ message: { content: "retry ok" } }] }));

      const resultPromise = executeWorkflowForTriggerEvent({
        workflow: makeWorkflow("wf-retry-default-budget"),
        workflowEvent: {
          id: "ev1",
          trigger: "trigger.chat.before_stream_start",
          when: true,
          steps: [
            {
              id: "run-llm",
              type: "step.run.llm_task",
              params: { model: "workflow-model", prompt_template: "hello" },
            },
          ],
        },
        event: makeBeforeStreamStartEvent(),
        state: { run_id: trustedWorkflowRunId("r1"), vars: {}, step_result: null },
      });

      await vi.advanceTimersByTimeAsync(100);
      await vi.advanceTimersByTimeAsync(200);
      const result = await resultPromise;

      expect(mockedChatCompletionsPost).toHaveBeenCalledTimes(3);
      expect(result.debugTrace).toEqual([
        expect.objectContaining({ status: "error_continue", retriable: true, retry_scheduled: true, attempt: 1 }),
        expect.objectContaining({ status: "error_continue", retriable: true, retry_scheduled: true, attempt: 2 }),
        expect.objectContaining({ status: "applied", attempt: 3 }),
      ]);
      expect(result.state.step_result).toEqual({ result_text: "retry ok" });
    });

    it("applies on_error only after retry exhaustion", async () => {
      vi.useFakeTimers();
      mockedChatCompletionsPost.mockRejectedValue({
        detail: "temporary timeout",
        error_code: "error.externalApi.openaiTimeout",
      });

      const resultPromise = executeBeforeStreamStartWithLlmBudget({
        workflow: { ...makeWorkflow("wf-retry-exhausted"), on_error: "continue" },
        workflowEvent: {
          id: "ev1",
          trigger: "trigger.chat.before_stream_start",
          when: true,
          steps: [
            {
              id: "run-llm",
              type: "step.run.llm_task",
              params: { model: "workflow-model", prompt_template: "hello" },
            },
            {
              id: "after-llm",
              type: "step.set.var",
              params: { name: "after", value: true },
            },
          ],
        },
        llmCallBudget: 3,
      });

      await vi.advanceTimersByTimeAsync(100);
      await vi.advanceTimersByTimeAsync(200);
      const result = await resultPromise;

      expect(mockedChatCompletionsPost).toHaveBeenCalledTimes(3);
      expect(result.debugTrace).toEqual(
        expect.arrayContaining([
          expect.objectContaining({
            status: "error_continue",
            step_id: "run-llm",
            retriable: true,
            retry_exhausted: true,
            attempt: 3,
          }),
          expect.objectContaining({ status: "applied", step_id: "after-llm", attempt: 1 }),
        ]),
      );
    });

    it("does not retry non-retriable validation failures", async () => {
      const result = await executeWorkflowForTriggerEvent({
        workflow: { ...makeWorkflow("wf-non-retriable"), on_error: "continue" },
        workflowEvent: {
          id: "ev1",
          trigger: "trigger.chat.before_stream_start",
          when: true,
          steps: [
            {
              id: "run-llm",
              type: "step.run.llm_task",
              params: { model: "", prompt_template: "hello" },
            },
            {
              id: "after-llm",
              type: "step.set.var",
              params: { name: "after", value: true },
            },
          ],
        },
        event: makeBeforeStreamStartEvent(),
        state: { run_id: trustedWorkflowRunId("r1"), vars: {}, step_result: null },
      });

      expect(mockedChatCompletionsPost).not.toHaveBeenCalled();
      expect(result.debugTrace).toEqual(
        expect.arrayContaining([
          expect.objectContaining({
            status: "error_continue",
            step_id: "run-llm",
            retriable: false,
            attempt: 1,
          }),
          expect.objectContaining({ status: "applied", step_id: "after-llm", attempt: 1 }),
        ]),
      );
    });

    it("keeps llm_task fallback after retry exhaustion", async () => {
      vi.useFakeTimers();
      mockedChatCompletionsPost.mockRejectedValue({
        detail: "temporary timeout",
        error_code: "error.externalApi.openaiTimeout",
      });

      const resultPromise = executeBeforeStreamStartWithLlmBudget({
        workflow: makeWorkflow("wf-retry-fallback"),
        workflowEvent: {
          id: "ev1",
          trigger: "trigger.chat.before_stream_start",
          when: true,
          steps: [
            {
              id: "run-llm",
              type: "step.run.llm_task",
              params: { model: "workflow-model", prompt_template: "hello", fallback: "stop_workflow" },
            },
          ],
        },
        llmCallBudget: 3,
      });

      await vi.advanceTimersByTimeAsync(100);
      await vi.advanceTimersByTimeAsync(200);
      const result = await resultPromise;

      expect(mockedChatCompletionsPost).toHaveBeenCalledTimes(3);
      expect(result.debugTrace).toEqual(
        expect.arrayContaining([
          expect.objectContaining({ retry_scheduled: true, attempt: 1 }),
          expect.objectContaining({ retry_scheduled: true, attempt: 2 }),
          expect.objectContaining({
            status: "error_stop_workflow",
            error: expect.stringContaining("temporary timeout"),
            error_code: "error.externalApi.openaiTimeout",
            retriable: true,
            retry_exhausted: true,
            attempt: 3,
          }),
        ]),
      );
      expect(result.notifications).toEqual([{ level: "warning", messageKey: "chat.workflow.stoppedAfterStepFailed" }]);
    });
  });

  describe("workflow_ui_action", () => {
    it("resolves event.chat.selected_model when provided", async () => {
      mockedChatCompletionsPost.mockResolvedValue(
        createCompletionResponse({ choices: [{ message: { content: "suggestion 1\nsuggestion 2\nsuggestion 3" } }] }),
      );

      const event: WorkflowUiActionTriggerEvent = {
        trigger: "trigger.chat.workflow_ui_action",
        event: {
          interaction: {
            workflow_id: buildWorkflowId("wf-1"),
            interaction_id: trustedWorkflowInteractionId("btn"),
            interaction_kind: "action",
            component: "button",
            event_kind: "action_clicked",
            value: null,
            values: null,
            payload: { action: "generate" },
          },
          chat: {
            session_id: parseSessionId("00000000-0000-4000-8000-000000000016"),
            message_id: null,
            selected_model: trustedWireModelId("gpt-4o-mini"),
          },
          request: {
            messages: [
              { role: "user", text_content: "hello", parts: [{ type: "text", text: "hello" }] },
              { role: "assistant", text_content: "hi there", parts: [{ type: "text", text: "hi there" }] },
            ],
          },
        },
      };
      const workflowEvent: WorkflowEventDefinition = {
        id: "manual-generate",
        trigger: "trigger.chat.workflow_ui_action",
        steps: [
          {
            id: "run-llm",
            type: "step.run.llm_task",
            params: {
              model: "{{event.chat.selected_model}}",
              prompt_template:
                "User: {{event.request.messages[-2].text_content}}\nAssistant: {{event.request.messages[-1].text_content}}",
              fallback: "stop_workflow",
            },
          },
        ],
      };

      const result = await executeWorkflowForTriggerEvent({
        workflow: makeWorkflow("wf-1"),
        workflowEvent,
        event,
        state: { run_id: trustedWorkflowRunId("r1"), vars: {}, step_result: null },
      });

      expect(mockedChatCompletionsPost).toHaveBeenCalledWith(
        expect.objectContaining({ body: expect.objectContaining({ model: "gpt-4o-mini" }) }),
      );
      expect(result.debugTrace).toEqual(
        expect.arrayContaining([expect.objectContaining({ status: "applied", step_id: "run-llm" })]),
      );
    });
  });
});
