import { describe, expect, it } from "vitest";
import { normalizeWorkflowDefinition } from "./usecases.validation";

const workflow = (overrides: Record<string, unknown>) => ({
  schema_version: 4,
  id: "00000000-0000-4000-8000-000000000001",
  name: "Input validation",
  enabled: true,
  events: [
    {
      id: "before-stream-start",
      trigger: "trigger.chat.before_stream_start",
      steps: [{ type: "step.set.var", params: { name: "x", value: 1 } }],
    },
  ],
  ...overrides,
});

describe("workflow input validation", () => {
  it("accepts the maximum text input length and rejects one character beyond it", () => {
    const definition = (max_length: number) =>
      workflow({
        inputs: {
          prompt: { type: "textarea", label: "Prompt", default: "", max_length },
        },
      });

    expect(() => normalizeWorkflowDefinition(definition(10000))).not.toThrow();
    expect(() => normalizeWorkflowDefinition(definition(10001))).toThrow();
  });

  it("keeps declarations through normalization", () => {
    const definition = normalizeWorkflowDefinition(
      workflow({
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
          prompt: {
            type: "textarea",
            label: "Prompt",
            default: "Be concise",
            max_length: 100,
            visible_if: { input: "language", equals: "en" },
          },
          use_history: { type: "boolean", label: "Use history", default: true },
        },
      }),
    );

    expect(definition.inputs).toMatchObject({
      language: { type: "select", default: "ja" },
      prompt: { type: "textarea", default: "Be concise" },
      use_history: { type: "boolean", default: true },
    });
  });

  it("keeps structured row declarations and rejects duplicate or empty columns", () => {
    const inputs = {
      glossary: {
        type: "rows",
        label: "Glossary",
        columns: [
          { name: "source", label: "Source", required: true },
          { name: "target", label: "Target", required: true },
        ],
        default: [],
      },
    };
    expect(normalizeWorkflowDefinition(workflow({ inputs })).inputs).toEqual(inputs);

    for (const columns of [
      [],
      [
        { name: "source", label: "Source" },
        { name: "source", label: "Again" },
      ],
    ]) {
      expect(() =>
        normalizeWorkflowDefinition(workflow({ inputs: { glossary: { ...inputs.glossary, columns } } })),
      ).toThrow();
    }
  });

  it("rejects undeclared and malformed template references", () => {
    for (const content_template of ["{{ inputs.language }}", "{{ inputs.language.part }}"]) {
      expect(() =>
        normalizeWorkflowDefinition(
          workflow({
            events: [
              {
                id: "before-stream-start",
                trigger: "trigger.chat.before_stream_start",
                steps: [{ type: "step.set.system", params: { content_template } }],
              },
            ],
          }),
        ),
      ).toThrow();
    }
  });

  it("rejects cyclic visibility conditions", () => {
    expect(() =>
      normalizeWorkflowDefinition(
        workflow({
          inputs: {
            first: {
              type: "select",
              label: "First",
              default: "yes",
              options: [{ value: "yes", label: "Yes" }],
              visible_if: { input: "second", equals: "yes" },
            },
            second: {
              type: "select",
              label: "Second",
              default: "yes",
              options: [{ value: "yes", label: "Yes" }],
              visible_if: { input: "first", equals: "yes" },
            },
          },
        }),
      ),
    ).toThrow("workflow input visible_if conditions must not contain cycles");
  });
});
