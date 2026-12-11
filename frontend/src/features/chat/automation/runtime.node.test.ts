import { afterEach, describe, expect, it, vi } from "vitest";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { zChatTemplateKwargs } from "@/types/api/zod.gen";
import { CLIENT_ERROR_CODE, ClientDetailedError } from "@/types/errors";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { applyBeforeStreamStartAutomation } from "./runtime";
import type { BeforeStreamStartTriggerEvent, WorkflowDefinition } from "./types";

vi.mock("uuid", async (importOriginal) => {
  const actual = await importOriginal<typeof import("uuid")>();
  return {
    ...actual,
    v4: vi.fn(() => "uuid-test-1"),
    validate: vi.fn(() => true),
    v7: vi.fn(() => "00000000-0000-4000-8000-000000000777"),
  };
});

const createEvent = (): BeforeStreamStartTriggerEvent => {
  return {
    trigger: "trigger.chat.before_stream_start",
    event: {
      chat: {
        selected_model: trustedWireModelId("gpt-4o-mini"),
        conversation_model: trustedWireModelId("gpt-4o-mini"),
        chat_params: {
          temperature: 0.7,
        },
        chat_prompt_config: null,
      },
      request: {
        messages: [],
        assistant_message_id: "assistant-1",
        regenerating_source_message_id: null,
        continuation_source_message_id: null,
        has_initial_content: false,
      },
    },
  };
};

describe("applyBeforeStreamStartAutomation", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it.each(["", "   "])("rejects an empty provider option key (%j) in the generated contract", (key) => {
    expect(zChatTemplateKwargs.safeParse({ [key]: "value" }).success).toBe(false);
  });

  it("rejects an invalid chat parameter patch before it reaches the stream request", async () => {
    const event = createEvent();
    event.event.chat.chat_params = { temperature: 3 };

    await expect(applyBeforeStreamStartAutomation({ event })).rejects.toThrow();
  });

  it("classifies invalid provider request options with safe field details", async () => {
    const workflow: WorkflowDefinition = {
      schema_version: 4,
      id: buildWorkflowId("trigger.chat.before_stream_start.invalid-provider-options"),
      name: "invalid provider options",
      enabled: true,
      execution_priority: 100,
      events: [
        {
          id: "e1",
          trigger: "trigger.chat.before_stream_start",
          steps: [
            {
              type: "step.set.provider_options",
              params: { chat_template_kwargs: { custom_option: { nested: "sentinel-invalid-value" } } },
            },
          ],
        },
      ],
    };

    const result = applyBeforeStreamStartAutomation({ event: createEvent(), workflows: [workflow] });

    await expect(result).rejects.toBeInstanceOf(ClientDetailedError);
    await expect(result).rejects.toMatchObject({ code: CLIENT_ERROR_CODE.CHAT_REQUEST_VALIDATION });
    await expect(result).rejects.toHaveProperty("safeDetail", expect.any(String));
    await expect(result).rejects.not.toThrow("sentinel-invalid-value");
  });

  it("resolves declared input defaults in workflow templates", async () => {
    const workflow: WorkflowDefinition = {
      schema_version: 4,
      id: buildWorkflowId("trigger.chat.before_stream_start.workflow-input-default"),
      name: "workflow input default",
      enabled: true,
      execution_priority: 100,
      inputs: {
        language: {
          type: "select",
          label: "Language",
          default: "ja",
          options: [
            { value: "ja", label: "Japanese" },
            { value: "en", label: "English" },
          ],
        },
      },
      events: [
        {
          id: "e1",
          trigger: "trigger.chat.before_stream_start",
          steps: [
            {
              type: "step.append.request_message",
              params: { role: "user", content_template: "Reply in {{ inputs.language }}." },
            },
          ],
        },
      ],
    };

    const result = await applyBeforeStreamStartAutomation({ event: createEvent(), workflows: [workflow] });

    expect(result.requestMessages[0]?.parts[0]).toMatchObject({ text: "Reply in ja." });
  });

  it("stops remaining steps when step.control.stop_workflow is returned", async () => {
    const workflows: WorkflowDefinition[] = [
      {
        schema_version: 4,
        id: buildWorkflowId("trigger.chat.before_stream_start.control-stop"),
        name: "control stop workflow",
        enabled: true,
        execution_priority: 100,
        on_error: "continue",
        events: [
          {
            id: "e1",
            trigger: "trigger.chat.before_stream_start",
            when: true,
            steps: [
              {
                type: "step.set.var",
                params: {
                  name: "before_stop",
                  value: "applied",
                },
              },
              {
                type: "step.control.stop_workflow",
              },
              {
                type: "step.set.var",
                params: {
                  name: "after_stop",
                  value: "skipped",
                },
              },
            ],
          },
        ],
      },
    ];

    const result = await applyBeforeStreamStartAutomation({
      event: createEvent(),
      workflows,
    });

    expect(result.debugTrace).toHaveLength(2);
    expect(result.debugTrace[0]?.step_type).toBe("step.set.var");
    expect(result.debugTrace[1]?.step_type).toBe("step.control.stop_workflow");
  });

  it("continues workflow on step error when on_error=continue", async () => {
    const workflows: WorkflowDefinition[] = [
      {
        schema_version: 4,
        id: buildWorkflowId("trigger.chat.before_stream_start.continue"),
        name: "continue workflow",
        enabled: true,
        execution_priority: 100,
        on_error: "continue",
        events: [
          {
            id: "e1",
            trigger: "trigger.chat.before_stream_start",
            when: true,
            steps: [
              {
                type: "step.append.request_message",
                params: {
                  role: "tool",
                  content_template: "invalid-role",
                },
              },
              {
                type: "step.set.chat_params",
                params: {
                  patch: {
                    top_p: 0.9,
                  },
                },
              },
            ],
          },
        ],
      },
    ];

    const result = await applyBeforeStreamStartAutomation({
      event: createEvent(),
      workflows,
    });

    expect(result.chatParams).toEqual({
      temperature: 0.7,
      top_p: 0.9,
    });
    expect(result.requestMessages).toEqual([]);
  });

  it("stops current workflow on step error when on_error=stop_workflow", async () => {
    const workflows: WorkflowDefinition[] = [
      {
        schema_version: 4,
        id: buildWorkflowId("trigger.chat.before_stream_start.stop"),
        name: "stop workflow",
        enabled: true,
        execution_priority: 100,
        on_error: "stop_workflow",
        events: [
          {
            id: "e1",
            trigger: "trigger.chat.before_stream_start",
            when: true,
            steps: [
              {
                type: "step.append.request_message",
                params: {
                  role: "tool",
                  content_template: "invalid-role",
                },
              },
              {
                type: "step.set.chat_params",
                params: {
                  patch: {
                    top_p: 0.1,
                  },
                },
              },
            ],
          },
        ],
      },
      {
        schema_version: 4,
        id: buildWorkflowId("trigger.chat.before_stream_start.next"),
        name: "next workflow",
        enabled: true,
        execution_priority: 101,
        on_error: "fail",
        events: [
          {
            id: "e1",
            trigger: "trigger.chat.before_stream_start",
            when: true,
            steps: [
              {
                type: "step.set.chat_params",
                params: {
                  patch: {
                    top_p: 0.8,
                  },
                },
              },
            ],
          },
        ],
      },
    ];

    const result = await applyBeforeStreamStartAutomation({
      event: createEvent(),
      workflows,
    });

    expect(result.chatParams).toEqual({
      temperature: 0.7,
      top_p: 0.8,
    });
    expect(result.requestMessages).toEqual([]);
  });

  it("fails on step error when on_error=fail", async () => {
    const workflows: WorkflowDefinition[] = [
      {
        schema_version: 4,
        id: buildWorkflowId("trigger.chat.before_stream_start.fail"),
        name: "fail workflow",
        enabled: true,
        execution_priority: 100,
        on_error: "fail",
        events: [
          {
            id: "e1",
            trigger: "trigger.chat.before_stream_start",
            when: true,
            steps: [
              {
                type: "step.append.request_message",
                params: {
                  role: "tool",
                  content_template: "invalid-role",
                },
              },
            ],
          },
        ],
      },
    ];

    await expect(
      applyBeforeStreamStartAutomation({
        event: createEvent(),
        workflows,
      }),
    ).rejects.toThrow(`workflow '${buildWorkflowId("trigger.chat.before_stream_start.fail")}' failed`);
  });

  it("returns appended request message on successful append step", async () => {
    const workflows: WorkflowDefinition[] = [
      {
        schema_version: 4,
        id: buildWorkflowId("trigger.chat.before_stream_start.append"),
        name: "append workflow",
        enabled: true,
        execution_priority: 100,
        on_error: "fail",
        events: [
          {
            id: "e1",
            trigger: "trigger.chat.before_stream_start",
            when: true,
            steps: [
              {
                type: "step.append.request_message",
                params: {
                  role: "user",
                  content_template: "policy",
                },
              },
            ],
          },
        ],
      },
    ];

    const result = await applyBeforeStreamStartAutomation({
      event: createEvent(),
      workflows,
    });

    expect(result.requestMessages).toEqual([
      expect.objectContaining({
        role: "user",
        text_content: "policy",
      }),
    ]);
  });

  it("tracks step.guard.max_runs per workflow_id and run_id", async () => {
    const workflows: WorkflowDefinition[] = [
      {
        schema_version: 4,
        id: buildWorkflowId("d8a7ec1b-7f72-4ff7-b2cc-dc6c6ec9c001"),
        name: "guard workflow",
        enabled: true,
        execution_priority: 100,
        on_error: "fail",
        events: [
          {
            id: "e1",
            trigger: "trigger.chat.before_stream_start",
            when: true,
            steps: [
              {
                type: "step.guard.max_runs",
                params: {
                  max_runs: 1,
                },
              },
            ],
          },
        ],
      },
    ];

    const first = await applyBeforeStreamStartAutomation({
      event: createEvent(),
      workflows,
    });
    const second = await applyBeforeStreamStartAutomation({
      event: createEvent(),
      workflows,
    });

    expect(first.debugTrace).toHaveLength(1);
    expect(first.debugTrace[0]?.status).toBe("applied");
    expect(second.debugTrace).toHaveLength(1);
    expect(second.debugTrace[0]?.status).toBe("applied");
  });

  it("uses uuid.v4 for generated workflow run_id", async () => {
    const workflows: WorkflowDefinition[] = [
      {
        schema_version: 4,
        id: buildWorkflowId("trigger.chat.before_stream_start.uuid"),
        name: "uuid workflow",
        enabled: true,
        execution_priority: 100,
        on_error: "fail",
        events: [
          {
            id: "e1",
            trigger: "trigger.chat.before_stream_start",
            when: true,
            steps: [{ type: "step.set.var", params: { name: "value", value: "ok" } }],
          },
        ],
      },
    ];

    const result = await applyBeforeStreamStartAutomation({
      event: createEvent(),
      workflows,
    });

    expect(result.debugTrace[0]?.run_id).toBe(
      `${buildWorkflowId("trigger.chat.before_stream_start.uuid")}:uuid-test-1`,
    );
  });
});
