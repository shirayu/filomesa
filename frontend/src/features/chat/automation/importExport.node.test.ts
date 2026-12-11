import { describe, expect, it } from "vitest";
import { buildWorkflowId, buildWorkflowPresetId } from "@/test/utils/semantic-type-builders";
import { parseWorkflowId } from "@/types/semantic-types.gen";
import { toWorkflowMini62Id } from "@/utils/workflowMini62Id";
import { exportWorkflow, exportWorkflows, importWorkflow, importWorkflows } from "./importExport";
import type { WorkflowDefinition } from "./types";
import { WorkflowUseCaseError } from "./usecases.error";
import { TEST_WORKFLOW_IDS } from "./usecases.test-helpers";

const createWorkflow = (overrides?: Partial<WorkflowDefinition>): WorkflowDefinition => ({
  schema_version: 4,
  id: buildWorkflowId(TEST_WORKFLOW_IDS.IMPORT_EXPORT),
  name: "import-export",
  description: "workflow description",
  enabled: true,
  execution_priority: 100,
  on_error: "continue",
  events: [
    {
      id: "before-stream-start",
      trigger: "trigger.chat.before_stream_start",
      when: true,
      steps: [{ type: "step.set.var", params: { name: "mode", value: "strict" } }],
    },
  ],
  ...overrides,
});

describe("automation workflow import/export", () => {
  it("exports stable JSON with all workflow fields", () => {
    const json = exportWorkflow(createWorkflow());

    expect(json).toContain('"schema_version": 4');
    expect(json).toContain(`"id": "${toWorkflowMini62Id(parseWorkflowId(TEST_WORKFLOW_IDS.IMPORT_EXPORT))}"`);
    expect(json).toContain('"execution_priority": 100');
    expect(json).toContain('"on_error": "continue"');
    expect(json).toContain('"events"');
    expect(json).toContain('"when": true');
  });

  it("keeps non-default fields during export", () => {
    const json = exportWorkflow(
      createWorkflow({
        description: "custom description",
        execution_priority: 10,
        on_error: "fail",
        events: [
          {
            id: "before-stream-start",
            trigger: "trigger.chat.before_stream_start",
            when: { "==": [{ var: "event.context.mode" }, "strict"] },
            on_error: "stop_workflow",
            steps: [{ type: "step.set.var", params: { name: "mode", value: "strict" } }],
          },
        ],
      }),
    );

    expect(json).toContain('"execution_priority": 10');
    expect(json).toContain('"on_error": "fail"');
    expect(json).toContain('"description": "custom description"');
    expect(json).toContain('"when"');
  });

  it("preserves portable preset origin across export and import", () => {
    const origin = {
      preset_id: buildWorkflowPresetId("before_stream_start/plamo3-translate"),
      version: "v2026-11-13 00:00 JST",
      source_fingerprint: "a".repeat(64),
    };

    const restored = importWorkflow(exportWorkflow(createWorkflow({ preset_origin: origin })));

    expect(restored.preset_origin).toEqual(origin);
  });

  it("omits blank description on export after normalization", () => {
    const json = exportWorkflow(createWorkflow({ description: undefined }));

    expect(json).not.toContain('"description"');
  });

  it("preserves every input declaration in the imported workflow export", () => {
    const declarations = {
      source_language: {
        type: "select",
        label: "Source language",
        default: "auto",
        options: [
          { value: "auto", label: "Detect automatically" },
          { value: "en", label: "English" },
        ],
      },
      target_language: {
        type: "select",
        label: "Target language",
        default: "ja",
        options: [
          { value: "ja", label: "Japanese" },
          { value: "en", label: "English" },
        ],
      },
      form: {
        type: "select",
        label: "Style",
        default: "natural",
        options: [{ value: "natural", label: "Natural" }],
      },
      glossary: {
        type: "rows",
        label: "Glossary",
        columns: [
          { name: "source", label: "Source", required: true },
          { name: "target", label: "Target", required: true },
        ],
        default: [],
      },
    } satisfies NonNullable<WorkflowDefinition["inputs"]>;
    const imported = importWorkflow(
      JSON.stringify(
        createWorkflow({
          inputs: declarations,
          events: [
            {
              id: "before-stream-start",
              trigger: "trigger.chat.before_stream_start",
              steps: [
                {
                  type: "step.set.system",
                  params: {
                    content_template:
                      "{{ inputs.source_language }} {{ inputs.target_language }} {{ inputs.form }} {{ inputs.glossary }}",
                  },
                },
              ],
            },
          ],
        }),
      ),
    );

    expect(JSON.parse(exportWorkflow(imported)).inputs).toEqual(declarations);
  });

  it("round-trips literal composer model ID aliases", () => {
    const workflow = createWorkflow({ composer_visibility: { model_id_contains: ["model-a", "modela"] } });
    const imported = importWorkflow(JSON.stringify(workflow));

    expect(imported.composer_visibility).toEqual({ model_id_contains: ["model-a", "modela"] });
    expect(JSON.parse(exportWorkflow(imported)).composer_visibility).toEqual({
      model_id_contains: ["model-a", "modela"],
    });
  });

  it("rejects the legacy regex composer visibility shape", () => {
    const invalid = {
      ...createWorkflow(),
      composer_visibility: { model_match: { mode: "regex", patterns: ["model-?3"] } },
    };
    expect(() => importWorkflow(JSON.stringify(invalid))).toThrow(WorkflowUseCaseError);
  });

  it("rejects empty or duplicate literal model ID aliases", () => {
    for (const aliases of [[], [""], ["modela", " MODELA "]]) {
      const invalid = { ...createWorkflow(), composer_visibility: { model_id_contains: aliases } };
      expect(() => importWorkflow(JSON.stringify(invalid))).toThrow(WorkflowUseCaseError);
    }
  });

  it("rejects unknown top-level keys on import", () => {
    const input = JSON.stringify({
      ...createWorkflow(),
      unknown_key: "x",
    });

    expect(() => importWorkflow(input)).toThrowError(WorkflowUseCaseError);
    expect(() => importWorkflow(input)).toThrow("unknown key");
  });

  it("rejects unknown step keys on import", () => {
    const input = JSON.stringify({
      ...createWorkflow(),
      events: [
        {
          id: "before-stream-start",
          trigger: "trigger.chat.before_stream_start",
          steps: [{ type: "step.set.var", invalid: true }],
        },
      ],
    });

    expect(() => importWorkflow(input)).toThrow("unknown key");
  });

  it("rejects missing required keys on import", () => {
    const input = JSON.stringify({
      schema_version: 4,
      id: TEST_WORKFLOW_IDS.MISSING_REQUIRED,
      enabled: true,
      events: [
        {
          id: "before-stream-start",
          trigger: "trigger.chat.before_stream_start",
          steps: [{ type: "step.set.var" }],
        },
      ],
    });

    expect(() => importWorkflow(input)).toThrow("missing required key");
  });

  it("rejects invalid trigger and unsupported step vocabulary on import", () => {
    const invalidTrigger = JSON.stringify({
      ...createWorkflow(),
      events: [
        {
          id: "before-stream-start",
          trigger: "trigger.chat.future_event",
          steps: [{ type: "step.set.var" }],
        },
      ],
    });
    const invalidStep = JSON.stringify({
      ...createWorkflow(),
      events: [
        {
          id: "before-stream-start",
          trigger: "trigger.chat.before_stream_start",
          steps: [{ type: "step.unknown.action" }],
        },
      ],
    });

    expect(() => importWorkflow(invalidTrigger)).toThrow("trigger is unsupported");
    expect(() => importWorkflow(invalidStep)).toThrow("type is unsupported");
  });

  it("preserves equivalence on import -> export -> import", () => {
    const initial = JSON.stringify(
      createWorkflow({
        description: "Round-trip description",
        execution_priority: 20,
        on_error: "stop_workflow",
        events: [
          {
            id: "before-stream-start",
            trigger: "trigger.chat.before_stream_start",
            when: { "==": [{ var: "event.context.mode" }, "strict"] },
            steps: [{ type: "step.set.var", params: { name: "mode", value: "strict" } }],
          },
        ],
      }),
    );

    const first = importWorkflow(initial);
    const exported = exportWorkflow(first);
    const second = importWorkflow(exported);

    expect(second).toEqual(first);
  });

  it("keeps description on import", () => {
    const input = JSON.stringify(createWorkflow({ description: "Imported description" }));

    const imported = importWorkflow(input);
    expect(imported.description).toBe("Imported description");
  });

  it("accepts Mini62ID on import", () => {
    const input = JSON.stringify({
      ...createWorkflow(),
      id: toWorkflowMini62Id(parseWorkflowId(TEST_WORKFLOW_IDS.IMPORT_EXPORT)),
    });

    const imported = importWorkflow(input);
    expect(imported.id).toBe(TEST_WORKFLOW_IDS.IMPORT_EXPORT);
  });

  it("exports and imports multiple workflows", () => {
    const workflows = [
      createWorkflow({ id: buildWorkflowId("00000000-0000-4000-8000-0000000000a1"), name: "a" }),
      createWorkflow({
        id: buildWorkflowId("00000000-0000-4000-8000-0000000000a2"),
        name: "b",
        execution_priority: 20,
      }),
    ];

    const json = exportWorkflows(workflows);
    const imported = importWorkflows(json);

    expect(imported).toHaveLength(2);
    expect(imported.map((workflow) => workflow.id)).toEqual([
      "00000000-0000-4000-8000-0000000000a1",
      "00000000-0000-4000-8000-0000000000a2",
    ]);
  });

  it("imports multiple workflows from JSONL", () => {
    const input = [
      JSON.stringify(createWorkflow({ id: buildWorkflowId("00000000-0000-4000-8000-0000000000b1"), name: "jsonl-a" })),
      "",
      JSON.stringify(createWorkflow({ id: buildWorkflowId("00000000-0000-4000-8000-0000000000b2"), name: "jsonl-b" })),
    ].join("\n");

    const imported = importWorkflows(input);

    expect(imported).toHaveLength(2);
    expect(imported.map((workflow) => workflow.id)).toEqual([
      "00000000-0000-4000-8000-0000000000b1",
      "00000000-0000-4000-8000-0000000000b2",
    ]);
  });

  it("imports a single workflow from one-line JSONL", () => {
    const input = JSON.stringify(createWorkflow({ id: buildWorkflowId("00000000-0000-4000-8000-0000000000b3") }));

    const imported = importWorkflow(input);

    expect(imported.id).toBe("00000000-0000-4000-8000-0000000000b3");
  });

  it("bulk export keeps default fields without omission", () => {
    const workflows = [createWorkflow({ id: buildWorkflowId("00000000-0000-4000-8000-0000000000a3"), name: "c" })];

    const json = exportWorkflows(workflows);

    expect(json).toContain('"execution_priority": 100');
    expect(json).toContain('"on_error": "continue"');
    expect(json).toContain('"when": true');
  });

  it("rejects invalid Mini62ID on import", () => {
    const input = JSON.stringify({
      ...createWorkflow(),
      id: "wf_invalid",
    });

    expect(() => importWorkflow(input)).toThrow("workflow is invalid");
  });

  it("rejects duplicated ids in bulk import payload", () => {
    const input = JSON.stringify([
      createWorkflow({ id: buildWorkflowId("00000000-0000-4000-8000-0000000000af") }),
      createWorkflow({ id: buildWorkflowId("00000000-0000-4000-8000-0000000000af") }),
    ]);

    expect(() => importWorkflows(input)).toThrow("duplicated");
  });

  it("rejects invalid JSONL lines on bulk import", () => {
    const input = [JSON.stringify(createWorkflow()), "{ invalid jsonl }"].join("\n");

    expect(() => importWorkflows(input)).toThrow("JSONL line 2");
  });

  it("rejects multiple workflows when single workflow import receives JSONL", () => {
    const input = [
      JSON.stringify(createWorkflow({ id: buildWorkflowId("00000000-0000-4000-8000-0000000000c1") })),
      JSON.stringify(createWorkflow({ id: buildWorkflowId("00000000-0000-4000-8000-0000000000c2") })),
    ].join("\n");

    expect(() => importWorkflow(input)).toThrow("exactly one workflow");
  });

  describe("import validation error branches", () => {
    it("rejects non-object json at top level", () => {
      const input = JSON.stringify("not-an-object");
      expect(() => importWorkflow(input)).toThrow("workflow JSON must be an object");
    });

    it("rejects when events key is not an array", () => {
      const input = JSON.stringify({
        ...createWorkflow(),
        events: "not-an-array",
      });
      expect(() => importWorkflow(input)).toThrow("workflow.events must be an array");
    });

    it("rejects when event is not an object", () => {
      const input = JSON.stringify({
        ...createWorkflow(),
        events: ["not-an-object"],
      });
      expect(() => importWorkflow(input)).toThrow("events[0] must be an object");
    });

    it("rejects when event.steps is not an array", () => {
      const input = JSON.stringify({
        ...createWorkflow(),
        events: [
          {
            id: "evt-1",
            trigger: "trigger.chat.before_stream_start",
            steps: "not-an-array",
          },
        ],
      });
      expect(() => importWorkflow(input)).toThrow("events[0].steps must be an array");
    });

    it("rejects when event.steps element is not an object", () => {
      const input = JSON.stringify({
        ...createWorkflow(),
        events: [
          {
            id: "evt-1",
            trigger: "trigger.chat.before_stream_start",
            steps: ["not-an-object"],
          },
        ],
      });
      expect(() => importWorkflow(input)).toThrow("events[0].steps[0] must be an object");
    });

    it("rejects empty payload on import", () => {
      expect(() => importWorkflow("   ")).toThrow("workflow JSON must be valid JSON");
    });

    it("includes line number in error message when JSONL line parsing fails", () => {
      const input = '{"schema_version": 4}\n{invalid: line2}';
      expect(() => importWorkflow(input)).toThrow("workflow JSONL line 2 must be valid JSON");
    });

    it("falls back to single import in importWorkflows if payload is not an array", () => {
      const input = JSON.stringify(createWorkflow({ name: "fallback-single" }));
      const result = importWorkflows(input);
      expect(result).toHaveLength(1);
      expect(result[0].name).toBe("fallback-single");
    });

    it("includes index in error message when one of workflows is invalid in array import", () => {
      const input = JSON.stringify([createWorkflow(), { invalid: "shape" }]);
      expect(() => importWorkflows(input)).toThrow("workflows[1] is invalid");
    });
  });
});
