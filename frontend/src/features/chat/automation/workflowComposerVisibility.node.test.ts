import { describe, expect, it } from "vitest";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";
import type { WorkflowDefinition } from "./types";
import { isWorkflowVisibleForComposer } from "./workflowComposerVisibility";

const workflow: WorkflowDefinition = {
  schema_version: 4,
  id: buildWorkflowId("workflow.composer.visibility"),
  name: "Model Alias Workflow",
  enabled: true,
  inputs: { target: { type: "text", label: "Target", default: "ja", max_length: 10 } },
  composer_visibility: { model_id_contains: ["model-a", "modela"] },
  events: [{ id: "translate", trigger: "trigger.chat.before_stream_start", steps: [{ type: "step.set.system" }] }],
};

describe("workflow composer visibility", () => {
  it.each([
    "provider/model-a-translate-0.8b",
    "provider/model-a-translate-2b-GGUF",
    "provider/model-a-translate-8b-FP8",
    "provider/model-a-translate-31b-W4A16",
    "PFNET/MODELA-TRANSLATE-2B",
  ])("matches the selected model ID case insensitively: %s", (modelId) =>
    expect(isWorkflowVisibleForComposer(workflow, modelId)).toBe(true),
  );

  it("hides model-conditioned workflows when the model is absent or does not match", () => {
    expect(isWorkflowVisibleForComposer(workflow, null)).toBe(false);
    expect(isWorkflowVisibleForComposer(workflow, "provider/other-model")).toBe(false);
  });

  it("matches literal aliases case insensitively", () => {
    const literal = {
      ...workflow,
      composer_visibility: { model_id_contains: ["model-a", "modela"] },
    };
    expect(isWorkflowVisibleForComposer(literal, "PFNET/MODELA-TRANSLATE-2B")).toBe(true);
    expect(isWorkflowVisibleForComposer(literal, "provider/other-model")).toBe(false);
  });

  it("treats alias punctuation as literal text", () => {
    const literal = { ...workflow, composer_visibility: { model_id_contains: ["model.?a"] } };
    expect(isWorkflowVisibleForComposer(literal, "provider/model.?a-model")).toBe(true);
    expect(isWorkflowVisibleForComposer(literal, "provider/model-a-model")).toBe(false);
  });

  it("shows input workflows without a model condition for any model", () => {
    const unconditional = { ...workflow, composer_visibility: undefined };
    expect(isWorkflowVisibleForComposer(unconditional, null)).toBe(true);
    expect(isWorkflowVisibleForComposer(unconditional, "provider/other-model")).toBe(true);
  });

  it("hides workflows without declared inputs", () => {
    expect(isWorkflowVisibleForComposer({ ...workflow, inputs: undefined }, "provider/modela")).toBe(false);
  });

  it("hides globally disabled workflows even when inputs and model aliases match", () => {
    expect(isWorkflowVisibleForComposer({ ...workflow, enabled: false }, "provider/modela")).toBe(false);
  });
});
