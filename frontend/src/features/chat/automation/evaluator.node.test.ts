import jsonLogic from "json-logic-js";
import { describe, expect, it, vi } from "vitest";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";
import whenFixture from "./__fixtures__/jsonlogic_when_cases.json";
import { DEFAULT_WHEN_VALIDATION_LIMITS } from "./constants";
import { evaluateWhenExpressionImpl } from "./evaluator.runtime";
import { selectEventsForTriggerImpl } from "./evaluator.selection";
import { validateWhenExpressionImpl } from "./evaluator.validation";
import { assertJsonObject } from "./executor.shared";
import type { JsonObject, WorkflowDefinition } from "./types";

describe("validateWhenExpression", () => {
  it("accepts boolean literal", () => {
    const result = validateWhenExpressionImpl(true);

    expect(result.ok).toBe(true);
  });

  it("accepts allowlisted operator expression", () => {
    const result = validateWhenExpressionImpl({
      and: [
        { ">=": [{ var: "event.stream.generated_chars" }, 600] },
        { in: ["YYY", { var: "event.stream.current_text" }] },
      ],
    });

    expect(result.ok).toBe(true);
  });

  it("rejects non-allowlisted operator", () => {
    const result = validateWhenExpressionImpl({
      map: [{ var: "event.values" }],
    });

    expect(result.ok).toBe(false);
    if (!result.ok) {
      expect(result.error.error_code).toBe("error.validation.fieldInvalid");
      expect(result.error.context?.operator).toBe("map");
    }
  });

  it("rejects expression exceeding max depth", () => {
    let expression: Record<string, unknown> = { var: "event.chat.id" };
    for (let i = 0; i < DEFAULT_WHEN_VALIDATION_LIMITS.maxDepth + 1; i += 1) {
      expression = { "!": expression };
    }

    const result = validateWhenExpressionImpl(expression);
    expect(result.ok).toBe(false);
    if (!result.ok) {
      expect(result.error.context?.max_depth).toBe(DEFAULT_WHEN_VALIDATION_LIMITS.maxDepth);
    }
  });

  it("rejects expression exceeding max node count", () => {
    const values: unknown[] = [];
    for (let i = 0; i < DEFAULT_WHEN_VALIDATION_LIMITS.maxNodeCount + 5; i += 1) {
      values.push(`v${i}`);
    }

    const result = validateWhenExpressionImpl({ in: ["target", values] });
    expect(result.ok).toBe(false);
    if (!result.ok) {
      expect(result.error.context?.max_node_count).toBe(DEFAULT_WHEN_VALIDATION_LIMITS.maxNodeCount);
    }
  });

  it("rejects logical operand overflow", () => {
    const operands: unknown[] = [];
    for (let i = 0; i < DEFAULT_WHEN_VALIDATION_LIMITS.maxLogicalOperands + 1; i += 1) {
      operands.push({ var: `vars.v${i}` });
    }

    const result = validateWhenExpressionImpl({ or: operands });
    expect(result.ok).toBe(false);
    if (!result.ok) {
      expect(result.error.context?.max_logical_operands).toBe(DEFAULT_WHEN_VALIDATION_LIMITS.maxLogicalOperands);
    }
  });

  it("accepts custom limits via options", () => {
    const result = validateWhenExpressionImpl(
      {
        and: [{ var: "event.a" }, { var: "event.b" }],
      },
      {
        limits: {
          maxDepth: 4,
          maxNodeCount: 10,
          maxLogicalOperands: 4,
        },
      },
    );

    expect(result.ok).toBe(true);
  });

  it("accepts custom allowed operators via options", () => {
    const result = validateWhenExpressionImpl(
      {
        equals: [{ var: "event.a" }, "x"],
      },
      {
        allowedOperators: ["var", "equals"],
      },
    );

    expect(result.ok).toBe(true);
  });
});

describe("evaluateWhenExpression", () => {
  it("evaluates json-logic expression with event vars and step_result", () => {
    const result = evaluateWhenExpressionImpl(
      {
        and: [
          { "==": [{ var: "event.chat.selected_model" }, "gpt-4o-mini"] },
          { "==": [{ var: "vars.mode" }, "strict"] },
          { "==": [{ var: "step_result.status" }, "ok"] },
        ],
      },
      {
        event: { chat: { selected_model: "gpt-4o-mini" } },
        vars: { mode: "strict" },
        step_result: { status: "ok" },
      },
    );

    expect(result).toBe(true);
  });

  it("selects workflow events from resolved boolean input values", () => {
    const workflow: WorkflowDefinition = {
      schema_version: 4,
      id: buildWorkflowId("workflow-when-input"),
      name: "Workflow input condition",
      enabled: true,
      inputs: { use_history: { type: "boolean", label: "Use history", default: false } },
      events: [
        {
          id: "e1",
          trigger: "trigger.chat.before_stream_start",
          when: { "==": [{ var: "inputs.use_history" }, false] },
          steps: [{ type: "step.set.var" }],
        },
      ],
    };

    const selected = selectEventsForTriggerImpl({
      workflows: [workflow],
      trigger: "trigger.chat.before_stream_start",
      context: { event: {} },
    });

    expect(selected).toHaveLength(1);
  });

  it("returns false for invalid when expression", () => {
    const result = evaluateWhenExpressionImpl(
      {
        map: [{ var: "event.values" }],
      } satisfies JsonObject,
      {
        event: {},
      },
    );

    expect(result).toBe(false);
  });

  it("returns false when json-logic evaluation throws", () => {
    const applySpy = vi.spyOn(jsonLogic, "apply").mockImplementation(() => {
      throw new Error("boom");
    });

    const result = evaluateWhenExpressionImpl(
      {
        "==": [{ var: "event.value" }, "x"],
      },
      {
        event: { value: "x" },
      },
    );

    expect(result).toBe(false);
    applySpy.mockRestore();
  });

  it("matches shared jsonlogic fixture cases", () => {
    for (const testCase of whenFixture.cases) {
      const actual = evaluateWhenExpressionImpl(assertJsonObject(testCase.expression, "fixture.expression"), {
        event: assertJsonObject(testCase.context.event, "fixture.context.event"),
        vars: assertJsonObject(testCase.context.vars ?? {}, "fixture.context.vars"),
        step_result:
          testCase.context.step_result === null || testCase.context.step_result === undefined
            ? null
            : assertJsonObject(testCase.context.step_result, "fixture.context.step_result"),
      });
      expect(actual, testCase.name).toBe(testCase.expected);
    }
  });

  it("treats omitted step_result as null", () => {
    const result = evaluateWhenExpressionImpl(
      {
        "==": [{ var: "step_result" }, null],
      },
      {
        event: {},
        vars: {},
      },
    );

    expect(result).toBe(true);
  });
});

describe("selectEventsForTrigger", () => {
  const baseWorkflow = (
    id: string,
    eventOverrides?: Partial<{ trigger: string; when: unknown; enabled: boolean }>,
    workflowOverrides?: Partial<WorkflowDefinition>,
  ): WorkflowDefinition => ({
    schema_version: 4,
    id: buildWorkflowId(id),
    name: "base",
    enabled: eventOverrides?.enabled ?? true,
    execution_priority: 100,
    on_error: "continue",
    events: [
      {
        id: "e1",
        trigger: eventOverrides?.trigger ?? "trigger.chat.before_stream_start",
        when:
          eventOverrides?.when === undefined || typeof eventOverrides.when === "boolean"
            ? (eventOverrides?.when ?? true)
            : assertJsonObject(eventOverrides.when, "event.when"),
        steps: [{ type: "step.set.var" }],
      },
    ],
    ...workflowOverrides,
  });

  it("skips events with enabled: false even when the workflow is enabled", () => {
    const workflowWithDisabledEvent: WorkflowDefinition = {
      schema_version: 4,
      id: buildWorkflowId("wf-with-disabled-event"),
      name: "base",
      enabled: true,
      execution_priority: 100,
      on_error: "continue",
      events: [
        {
          id: "disabled-event",
          trigger: "trigger.chat.before_stream_start",
          enabled: false,
          when: true,
          steps: [{ type: "step.set.var" }],
        },
      ],
    };

    const selected = selectEventsForTriggerImpl({
      workflows: [workflowWithDisabledEvent],
      trigger: "trigger.chat.before_stream_start",
      context: { event: {} },
    });

    expect(selected).toHaveLength(0);
  });

  it("selects events by enabled + trigger + when", () => {
    const workflows = [
      baseWorkflow("00000000-0000-4000-8000-000000000010", { when: true }),
      baseWorkflow("trigger.chat.before_stream_start.skip.false", { when: false }),
      baseWorkflow("trigger.chat.before_stream_start.skip.disabled", { enabled: false }),
      baseWorkflow("trigger.chat.stream_finished.skip.trigger", { trigger: "trigger.chat.stream_finished" }),
      baseWorkflow("00000000-0000-4000-8000-000000000011", {
        when: { "==": [{ var: "event.chat.selected_model" }, "model-a"] },
      }),
    ];

    const selected = selectEventsForTriggerImpl({
      workflows,
      trigger: "trigger.chat.before_stream_start",
      context: {
        event: { chat: { selected_model: "model-a" } },
      },
    });

    expect(selected.map((s) => s.workflow.id)).toEqual([
      buildWorkflowId("00000000-0000-4000-8000-000000000010"),
      buildWorkflowId("00000000-0000-4000-8000-000000000011"),
    ]);
  });

  it("uses event when for execution even when composer visibility matches", () => {
    const workflow: WorkflowDefinition = {
      ...baseWorkflow("composer-visible-plamo", {
        when: { in: ["plamo-3", { var: "event.chat.selected_model" }] },
      }),
      composer_visibility: { model_id_contains: ["plamo-3"] },
    };

    const otherModelEvents = selectEventsForTriggerImpl({
      workflows: [workflow],
      trigger: "trigger.chat.before_stream_start",
      context: { event: { chat: { selected_model: "gpt-4o-mini" } } },
    });
    const plamoEvents = selectEventsForTriggerImpl({
      workflows: [workflow],
      trigger: "trigger.chat.before_stream_start",
      context: { event: { chat: { selected_model: "plamo-3-translate-31b" } } },
    });

    expect(otherModelEvents).toHaveLength(0);
    expect(plamoEvents).toHaveLength(1);
  });

  it("sorts by execution_priority then workflow id then event id", () => {
    const workflows = [
      baseWorkflow("00000000-0000-4000-8000-000000000003", {}, { execution_priority: 200 }),
      baseWorkflow("00000000-0000-4000-8000-000000000002", {}, { execution_priority: 100 }),
      baseWorkflow(
        "00000000-0000-4000-8000-000000000001",
        {},
        {
          execution_priority: 100,
          events: [
            {
              id: "z",
              trigger: "trigger.chat.before_stream_start",
              when: true,
              steps: [{ type: "step.set.var" }],
            },
            {
              id: "a",
              trigger: "trigger.chat.before_stream_start",
              when: true,
              steps: [{ type: "step.set.var" }],
            },
          ],
        },
      ),
    ];

    const selected = selectEventsForTriggerImpl({
      workflows,
      trigger: "trigger.chat.before_stream_start",
      context: {
        event: {},
      },
    });

    expect(selected.map((s) => `${s.workflow.id}:${s.event.id}`)).toEqual([
      `${buildWorkflowId("00000000-0000-4000-8000-000000000001")}:a`,
      `${buildWorkflowId("00000000-0000-4000-8000-000000000001")}:z`,
      `${buildWorkflowId("00000000-0000-4000-8000-000000000002")}:e1`,
      `${buildWorkflowId("00000000-0000-4000-8000-000000000003")}:e1`,
    ]);
  });
});
