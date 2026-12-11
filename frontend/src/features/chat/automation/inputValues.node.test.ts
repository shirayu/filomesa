import fs from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { z } from "zod";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { parseWorkflowInputs } from "./inputValidation";
import { assertWorkflowInputValuesValid, resolveWorkflowInputValues } from "./inputValues";
import type { WorkflowDefinition } from "./types";

const rowFixtureSchema = z.array(z.record(z.string(), z.string()));
const rowsFixtureSchema = z.object({
  declaration: z.record(z.string(), z.unknown()),
  input_rows: rowFixtureSchema,
  expected_rows: rowFixtureSchema,
  all_empty_input_rows: rowFixtureSchema,
  expected_all_empty_rows: rowFixtureSchema,
  invalid_required_input_rows: rowFixtureSchema,
});
const rowsFixture = rowsFixtureSchema.parse(
  JSON.parse(
    fs.readFileSync(path.resolve(process.cwd(), "tests/fixtures/workflow_inputs/structured_rows.json"), "utf8"),
  ),
);

const workflow: WorkflowDefinition = {
  schema_version: 4,
  id: buildWorkflowId("workflow-input-values-test"),
  name: "Input values",
  enabled: true,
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
      type: "text",
      label: "Prompt",
      default: "default prompt",
      max_length: 20,
      visible_if: { input: "language", equals: "en" },
    },
    use_history: { type: "boolean", label: "Use history", default: true },
  },
  events: [
    {
      id: "e1",
      trigger: "trigger.chat.before_stream_start",
      steps: [{ type: "step.set.var", params: { name: "x", value: 1 } }],
    },
  ],
};

describe("resolveWorkflowInputValues", () => {
  it("preserves the empty selection used for source language auto-detection", () => {
    const inputs = parseWorkflowInputs({
      source_language: {
        type: "select",
        label: "Source language",
        default: "",
        options: [
          { value: "", label: "Auto-detect" },
          { value: "ja", label: "Japanese" },
        ],
      },
    });
    const workflowWithAutoDetect: WorkflowDefinition = {
      ...workflow,
      inputs,
    };

    expect(resolveWorkflowInputValues(workflowWithAutoDetect)).toEqual({ source_language: "" });
    expect(resolveWorkflowInputValues(workflowWithAutoDetect, { source_language: "ja" })).toEqual({
      source_language: "ja",
    });
  });

  it("uses default for a hidden input even when an override exists", () => {
    expect(resolveWorkflowInputValues(workflow, { prompt: "hidden override" })).toEqual({
      language: "ja",
      prompt: "default prompt",
      use_history: true,
    });
  });

  it("uses a valid override when its visibility condition is true", () => {
    expect(resolveWorkflowInputValues(workflow, { language: "en", prompt: "custom" })).toEqual({
      language: "en",
      prompt: "custom",
      use_history: true,
    });
  });

  it("keeps boolean defaults and accepts only boolean overrides", () => {
    expect(resolveWorkflowInputValues(workflow)).toMatchObject({ use_history: true });
    expect(resolveWorkflowInputValues(workflow, { use_history: false })).toMatchObject({ use_history: false });
    expect(resolveWorkflowInputValues(workflow, { use_history: "false" })).toMatchObject({ use_history: true });
  });

  it("falls back to the default for invalid select and text overrides", () => {
    expect(resolveWorkflowInputValues(workflow, { language: "fr", prompt: "this is much too long" })).toEqual({
      language: "ja",
      prompt: "default prompt",
      use_history: true,
    });
  });

  it("normalizes structured rows against an independent fixture", () => {
    const inputs = parseWorkflowInputs({ glossary: rowsFixture.declaration });
    const rowsWorkflow = { ...workflow, inputs };

    expect(resolveWorkflowInputValues(rowsWorkflow, { glossary: rowsFixture.input_rows }).glossary).toEqual(
      rowsFixture.expected_rows,
    );
    expect(resolveWorkflowInputValues(rowsWorkflow, { glossary: rowsFixture.all_empty_input_rows }).glossary).toEqual(
      rowsFixture.expected_all_empty_rows,
    );
    expect(
      resolveWorkflowInputValues(rowsWorkflow, { glossary: rowsFixture.invalid_required_input_rows }).glossary,
    ).toEqual([]);
  });

  it("rejects a partially filled required row before workflow execution", () => {
    const invalidWorkflow: WorkflowDefinition = {
      ...workflow,
      inputs: {
        glossary: {
          type: "rows",
          label: "Glossary",
          columns: [
            { name: "source", label: "Source", required: true },
            { name: "target", label: "Target", required: true },
          ],
          default: [{ source: "hello", target: "", note: "greeting" }],
        },
      },
    };

    expect(() => assertWorkflowInputValuesValid(invalidWorkflow)).toThrow("incomplete required row");
  });
});
