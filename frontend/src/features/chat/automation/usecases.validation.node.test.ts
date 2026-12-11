import { describe, expect, it } from "vitest";
import { WORKFLOW_TRIGGER_TYPES, WORKFLOW_USECASE_ERROR_CODE } from "@/types/workflow/contracts.gen";
import { SUPPORTED_STEP_TYPES } from "./types";
import { WorkflowUseCaseError } from "./usecases.error";
import { normalizeWorkflowDefinition } from "./usecases.validation";

const BASE_WORKFLOW = {
  schema_version: 4,
  id: "00000000-0000-4000-8000-000000000001",
  name: "Test Workflow",
  enabled: true,
  execution_priority: 100,
  on_error: "fail",
};

const makeWorkflow = (overrides: Record<string, unknown>) => {
  const { trigger, when, steps, ...workflowOverrides } = overrides;
  return {
    ...BASE_WORKFLOW,
    events: [
      {
        id: "before-stream-start",
        trigger: trigger ?? "trigger.chat.before_stream_start",
        ...(when !== undefined ? { when } : {}),
        steps: steps ?? [{ type: "step.set.var", params: { name: "x", value: 1 } }],
      },
    ],
    ...workflowOverrides,
  };
};

describe("normalizeWorkflowDefinition", () => {
  describe("supported trigger allowlist", () => {
    it.each(WORKFLOW_TRIGGER_TYPES)("accepts supported trigger: %s", (trigger) => {
      expect(() => normalizeWorkflowDefinition(makeWorkflow({ trigger }))).not.toThrow();
    });

    it("rejects a well-formed but unsupported trigger", () => {
      expect(() => normalizeWorkflowDefinition(makeWorkflow({ trigger: "trigger.chat.future_event" }))).toThrow(
        expect.objectContaining({
          message: expect.stringContaining("trigger is unsupported"),
        }),
      );
    });

    it("rejects unsupported trigger with INVALID error code", () => {
      try {
        normalizeWorkflowDefinition(makeWorkflow({ trigger: "trigger.chat.future_event" }));
        expect.fail("should have thrown");
      } catch (err) {
        expect(err).toBeInstanceOf(WorkflowUseCaseError);
        expect(err).toBeInstanceOf(WorkflowUseCaseError);
        if (err instanceof WorkflowUseCaseError) expect(err.code).toBe(WORKFLOW_USECASE_ERROR_CODE.INVALID);
      }
    });
  });

  describe("supported step type allowlist", () => {
    const stepParamsFor = (stepType: string): Record<string, unknown> => {
      if (["step.control.pause_generation", "step.control.resume_generation"].includes(stepType)) {
        return {};
      }
      if (stepType === "step.extract.json_path") {
        return { input: { key: "value" }, path: "key" };
      }
      if (stepType === "step.guard.cooldown") {
        return { cooldown_ms: 1000 };
      }
      if (stepType === "step.notify.user") {
        return { level: "info", message_template: "Hello" };
      }
      if (stepType === "step.set.provider_options") {
        return { chat_template_kwargs: { target_lang: "en" } };
      }
      return { patch: {}, name: "x", value: 1, role: "user", content_template: "x" };
    };

    it.each(SUPPORTED_STEP_TYPES)("accepts supported step type: %s", (stepType) => {
      const steps =
        stepType === "step.control.pause_generation" || stepType === "step.control.resume_generation"
          ? [
              { type: "step.guard.max_runs", params: { max_runs: 1 } },
              { type: stepType, params: {} },
            ]
          : [{ type: stepType, params: stepParamsFor(stepType) }];
      const workflow = makeWorkflow({ steps });
      expect(() => normalizeWorkflowDefinition(workflow)).not.toThrow();
    });

    it("rejects an unsupported step type with a generic error message", () => {
      const workflow = makeWorkflow({
        steps: [{ type: "step.unknown.future_step" }],
      });
      expect(() => normalizeWorkflowDefinition(workflow)).toThrow(
        expect.objectContaining({
          message: expect.stringContaining("unsupported"),
        }),
      );
    });

    it("rejects unsupported step type with INVALID error code", () => {
      const workflow = makeWorkflow({
        steps: [{ type: "step.unknown.future_step" }],
      });
      try {
        normalizeWorkflowDefinition(workflow);
        expect.fail("should have thrown");
      } catch (err) {
        expect(err).toBeInstanceOf(WorkflowUseCaseError);
        expect(err).toBeInstanceOf(WorkflowUseCaseError);
        if (err instanceof WorkflowUseCaseError) expect(err.code).toBe(WORKFLOW_USECASE_ERROR_CODE.INVALID);
      }
    });

    it("error message does not mention internal rollout names", () => {
      const workflow = makeWorkflow({
        steps: [{ type: "step.unknown.future_step" }],
      });
      try {
        normalizeWorkflowDefinition(workflow);
        expect.fail("should have thrown");
      } catch (err) {
        expect(err).toBeInstanceOf(Error);
        if (err instanceof Error) expect(err.message).not.toContain("Gate");
      }
    });

    it("accepts step.set.system with content_template", () => {
      const workflow = makeWorkflow({
        steps: [
          {
            type: "step.set.system",
            params: { content_template: "You are a helpful assistant." },
          },
        ],
      });
      expect(() => normalizeWorkflowDefinition(workflow)).not.toThrow();
    });

    it("accepts step.append.request_message with role='user'", () => {
      const workflow = makeWorkflow({
        steps: [
          {
            type: "step.append.request_message",
            params: { role: "user", content_template: "Respond in JSON." },
          },
        ],
      });
      expect(() => normalizeWorkflowDefinition(workflow)).not.toThrow();
    });

    it("accepts step.append.request_message with role='assistant'", () => {
      const workflow = makeWorkflow({
        steps: [
          {
            type: "step.append.request_message",
            params: { role: "assistant", content_template: "Sure, here is" },
          },
        ],
      });
      expect(() => normalizeWorkflowDefinition(workflow)).not.toThrow();
    });

    it("rejects step.append.request_message with role='system'", () => {
      const workflow = makeWorkflow({
        steps: [
          {
            type: "step.append.request_message",
            params: { role: "system", content_template: "You are helpful." },
          },
        ],
      });
      expect(() => normalizeWorkflowDefinition(workflow)).toThrow(
        expect.objectContaining({
          message: expect.stringContaining("role='system'"),
        }),
      );
    });

    it("rejects step.append.request_message with role='system' with INVALID error code", () => {
      const workflow = makeWorkflow({
        steps: [
          {
            type: "step.append.request_message",
            params: { role: "system", content_template: "You are helpful." },
          },
        ],
      });
      try {
        normalizeWorkflowDefinition(workflow);
        expect.fail("should have thrown");
      } catch (err) {
        expect(err).toBeInstanceOf(WorkflowUseCaseError);
        expect(err).toBeInstanceOf(WorkflowUseCaseError);
        if (err instanceof WorkflowUseCaseError) expect(err.code).toBe(WORKFLOW_USECASE_ERROR_CODE.INVALID);
      }
    });

    it("rejects pause_generation without guard.max_runs", () => {
      const workflow = makeWorkflow({
        steps: [{ type: "step.control.pause_generation" }],
      });
      expect(() => normalizeWorkflowDefinition(workflow)).toThrow(
        "step.control.pause_generation and step.control.resume_generation require step.guard.max_runs in the same workflow",
      );
    });

    it("accepts pause_generation when guard.max_runs exists in the same workflow", () => {
      const workflow = makeWorkflow({
        steps: [{ type: "step.guard.max_runs", params: { max_runs: 2 } }, { type: "step.control.pause_generation" }],
      });
      expect(() => normalizeWorkflowDefinition(workflow)).not.toThrow();
    });
  });

  describe("step id validation", () => {
    it("allows steps without id", () => {
      const workflow = makeWorkflow({
        steps: [{ type: "step.set.var", params: { name: "x", value: 1 } }],
      });
      expect(() => normalizeWorkflowDefinition(workflow)).not.toThrow();
    });

    it("rejects duplicate step ids", () => {
      const workflow = makeWorkflow({
        steps: [
          { type: "step.set.var", id: "dup", params: { name: "x", value: 1 } },
          { type: "step.set.var", id: "dup", params: { name: "y", value: 2 } },
        ],
      });
      expect(() => normalizeWorkflowDefinition(workflow)).toThrow(WorkflowUseCaseError);
    });

    it("rejects an empty step id string", () => {
      const workflow = makeWorkflow({
        steps: [{ type: "step.set.var", id: "   ", params: { name: "x", value: 1 } }],
      });
      expect(() => normalizeWorkflowDefinition(workflow)).toThrow(WorkflowUseCaseError);
    });
  });

  describe("basic field validation", () => {
    it("accepts description and trims surrounding whitespace", () => {
      const normalized = normalizeWorkflowDefinition(
        makeWorkflow({
          description: "  workflow summary  ",
          steps: [{ type: "step.set.var", params: { name: "x", value: 1 } }],
        }),
      );
      expect(normalized.description).toBe("workflow summary");
    });

    it("treats blank description as unset", () => {
      const normalized = normalizeWorkflowDefinition(
        makeWorkflow({
          description: "   ",
          steps: [{ type: "step.set.var", params: { name: "x", value: 1 } }],
        }),
      );
      expect(normalized.description).toBeUndefined();
    });

    it("rejects non-string description", () => {
      expect(() =>
        normalizeWorkflowDefinition(
          makeWorkflow({
            description: 123,
            steps: [{ type: "step.set.var", params: { name: "x", value: 1 } }],
          }),
        ),
      ).toThrow(WorkflowUseCaseError);
    });

    it("rejects non-object input", () => {
      expect(() => normalizeWorkflowDefinition("not-an-object")).toThrow(WorkflowUseCaseError);
    });

    it("rejects missing events", () => {
      const { events: _events, ...noEvents } = makeWorkflow({});
      expect(() => normalizeWorkflowDefinition(noEvents)).toThrow(WorkflowUseCaseError);
    });

    it("rejects empty events array", () => {
      expect(() => normalizeWorkflowDefinition(makeWorkflow({ events: [] }))).toThrow(WorkflowUseCaseError);
    });

    it("rejects invalid UUID for id", () => {
      expect(() => normalizeWorkflowDefinition(makeWorkflow({ id: "not-a-uuid" }))).toThrow(WorkflowUseCaseError);
    });
  });

  describe("additional edge case validations", () => {
    it("rejects non-integer execution_priority", () => {
      expect(() =>
        normalizeWorkflowDefinition(
          makeWorkflow({
            execution_priority: 1.5,
          }),
        ),
      ).toThrow("execution_priority must be an integer");
    });

    it("rejects invalid on_error value", () => {
      expect(() =>
        normalizeWorkflowDefinition(
          makeWorkflow({
            on_error: "invalid-policy",
          }),
        ),
      ).toThrow("on_error must be continue, stop_workflow, or fail");
    });

    it("rejects invalid when expression", () => {
      expect(() =>
        normalizeWorkflowDefinition(
          makeWorkflow({
            when: { invalid_operator: [1, 2] },
          }),
        ),
      ).toThrow("when expression");
    });

    it("rejects non-object event in events array", () => {
      expect(() =>
        normalizeWorkflowDefinition({
          ...BASE_WORKFLOW,
          events: ["not-an-object"],
        }),
      ).toThrow("events[0] must be an object");
    });

    it("rejects invalid event id", () => {
      expect(() =>
        normalizeWorkflowDefinition({
          ...BASE_WORKFLOW,
          events: [
            {
              id: "  ",
              trigger: "trigger.chat.before_stream_start",
              steps: [],
            },
          ],
        }),
      ).toThrow("events[0].id must be a non-empty string");
    });

    it("rejects duplicate event ids", () => {
      expect(() =>
        normalizeWorkflowDefinition({
          ...BASE_WORKFLOW,
          events: [
            {
              id: "evt-1",
              trigger: "trigger.chat.before_stream_start",
              steps: [{ type: "step.set.var", params: { name: "x", value: 1 } }],
            },
            {
              id: "evt-1",
              trigger: "trigger.chat.before_stream_start",
              steps: [{ type: "step.set.var", params: { name: "y", value: 2 } }],
            },
          ],
        }),
      ).toThrow("duplicate event.id is not allowed");
    });

    it("rejects empty steps array", () => {
      expect(() =>
        normalizeWorkflowDefinition(
          makeWorkflow({
            steps: [],
          }),
        ),
      ).toThrow("steps must be a non-empty array");
    });

    it("rejects non-object step in steps array", () => {
      expect(() =>
        normalizeWorkflowDefinition(
          makeWorkflow({
            steps: ["not-an-object"],
          }),
        ),
      ).toThrow("steps[0] must be an object");
    });

    it("rejects invalid step type", () => {
      expect(() =>
        normalizeWorkflowDefinition(
          makeWorkflow({
            steps: [{ type: "invalid.type" }],
          }),
        ),
      ).toThrow("steps[0].type is invalid");
    });

    it("rejects non-object step params", () => {
      expect(() =>
        normalizeWorkflowDefinition(
          makeWorkflow({
            steps: [
              {
                type: "step.set.var",
                params: "not-an-object",
              },
            ],
          }),
        ),
      ).toThrow("steps[0].params must be an object");
    });

    it("rejects step.extract.json_path with empty path segment", () => {
      expect(() =>
        normalizeWorkflowDefinition(
          makeWorkflow({
            steps: [
              {
                type: "step.extract.json_path",
                params: {
                  input: {},
                  path: "a..b",
                },
              },
            ],
          }),
        ),
      ).toThrow("steps[0].params.path must not contain empty segments");
    });

    it("rejects step.extract.json_path without input key", () => {
      expect(() =>
        normalizeWorkflowDefinition(
          makeWorkflow({
            steps: [
              {
                type: "step.extract.json_path",
                params: {
                  path: "a.b",
                },
              },
            ],
          }),
        ),
      ).toThrow("steps[0].params.input is required");
    });

    it("rejects step.notify.user with invalid level", () => {
      expect(() =>
        normalizeWorkflowDefinition(
          makeWorkflow({
            steps: [
              {
                type: "step.notify.user",
                params: {
                  level: "invalid-level",
                  message_template: "msg",
                },
              },
            ],
          }),
        ),
      ).toThrow("steps[0].params.level must be one of: info, warning, error");
    });

    it("rejects step.notify.user with empty message_template", () => {
      expect(() =>
        normalizeWorkflowDefinition(
          makeWorkflow({
            steps: [
              {
                type: "step.notify.user",
                params: {
                  level: "info",
                  message_template: "   ",
                },
              },
            ],
          }),
        ),
      ).toThrow("steps[0].params.message_template must be a non-empty string");
    });
  });

  describe("assertUserId and assertWorkflowId", () => {
    it("assertUserId rejects invalid user ids", async () => {
      const { assertUserId } = await import("./usecases.validation");
      expect(() => assertUserId("")).toThrow("user_id must be a non-empty string");
      expect(() => assertUserId(123)).toThrow("user_id must be a non-empty string");
    });

    it("assertWorkflowId rejects invalid workflow ids", async () => {
      const { assertWorkflowId } = await import("./usecases.validation");
      expect(() => assertWorkflowId("")).toThrow("workflowId must be a non-empty string");
      expect(() => assertWorkflowId(123)).toThrow("workflowId must be a non-empty string");
    });
  });
});
