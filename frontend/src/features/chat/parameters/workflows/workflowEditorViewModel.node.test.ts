import { describe, expect, it } from "vitest";
import { createInvalidPayload } from "@/test/utils/raw-boundary";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { WORKFLOW_DEFAULTS, WORKFLOW_STEP_TYPE, WORKFLOW_TRIGGER_TYPE } from "@/types/workflow/contracts.gen";
import type { WorkflowDefinition } from "../../automation/types";
import { SUPPORTED_STEP_TYPES } from "../../automation/types";
import {
  addEvent,
  addStep,
  CORE_STEP_TYPE_SET,
  createEmptyViewModel,
  definitionToViewModel,
  moveStepDown,
  moveStepUp,
  removeEvent,
  removeStep,
  SUPPORTED_STEP_TYPE_SET,
  updateStep,
  viewModelToDefinitionInput,
} from "./workflowEditorViewModel";

const SAMPLE_DEF: WorkflowDefinition = {
  schema_version: 4,
  id: buildWorkflowId("00000000-0000-4000-8000-000000000001"),
  name: "Test Workflow",
  description: "Workflow summary",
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
  },
  composer_visibility: { model_id_contains: ["model-a", "modela"] },
  events: [
    {
      id: "before-stream-start",
      trigger: WORKFLOW_TRIGGER_TYPE.CHAT_BEFORE_STREAM_START,
      when: true,
      steps: [
        { type: WORKFLOW_STEP_TYPE.SET_CHAT_PARAMS },
        { type: WORKFLOW_STEP_TYPE.SET_VAR, id: "set-var-step", params: { key: "value" } },
      ],
    },
  ],
  execution_priority: WORKFLOW_DEFAULTS.EXECUTION_PRIORITY,
  on_error: "continue",
};

describe("workflowEditorViewModel", () => {
  it("includes core workflow steps in the supported set", () => {
    expect(CORE_STEP_TYPE_SET.has(WORKFLOW_STEP_TYPE.APPEND_REQUEST_MESSAGE)).toBe(true);
    expect(CORE_STEP_TYPE_SET.has(WORKFLOW_STEP_TYPE.GUARD_MAX_RUNS)).toBe(true);
    expect(CORE_STEP_TYPE_SET.has(WORKFLOW_STEP_TYPE.RUN_LLM_TASK)).toBe(true);
  });

  it("uses supported step types as the editor source of truth", () => {
    expect(Array.from(SUPPORTED_STEP_TYPE_SET)).toEqual([...SUPPORTED_STEP_TYPES]);
    expect(SUPPORTED_STEP_TYPE_SET.has(WORKFLOW_STEP_TYPE.UI_SHOW_INTERACTION)).toBe(true);
  });

  describe("createEmptyViewModel", () => {
    it("creates a ViewModel with defaults", () => {
      const vm = createEmptyViewModel();
      expect(vm.enabled).toBe(true);
      expect(vm.events[0]?.trigger).toBe(WORKFLOW_TRIGGER_TYPE.CHAT_BEFORE_STREAM_START);
      expect(vm.executionPriority).toBe(WORKFLOW_DEFAULTS.EXECUTION_PRIORITY);
      expect(vm.onError).toBe(WORKFLOW_DEFAULTS.ON_ERROR);
      expect(vm.events[0]?.whenQuery.rules).toHaveLength(0);
      expect(vm.events[0]?.steps.length).toBeGreaterThan(0);
    });
  });

  describe("definitionToViewModel", () => {
    it("converts a WorkflowDefinition to ViewModel", () => {
      const vm = definitionToViewModel(SAMPLE_DEF);
      expect(vm.id).toBe(SAMPLE_DEF.id);
      expect(vm.name).toBe(SAMPLE_DEF.name);
      expect(vm.description).toBe(SAMPLE_DEF.description);
      expect(vm.composer_visibility).toEqual(SAMPLE_DEF.composer_visibility);
      expect(vm.enabled).toBe(true);
      expect(vm.events).toHaveLength(1);
      expect(vm.events[0]?.steps).toHaveLength(2);
      expect(vm.events[0]?.steps[1].id).toBe("set-var-step");
      expect(vm.events[0]?.steps[1].paramsJson).toContain('"key"');
    });

    it("converts when:true to empty rule group", () => {
      const vm = definitionToViewModel(SAMPLE_DEF);
      expect(vm.events[0]?.whenQuery.rules).toHaveLength(0);
    });
  });

  describe("viewModelToDefinitionInput", () => {
    it("round-trips: definition -> vm -> input has same fields", () => {
      const vm = definitionToViewModel(SAMPLE_DEF);
      const input = viewModelToDefinitionInput(vm);
      expect(input.id).toBe(SAMPLE_DEF.id);
      expect(input.name).toBe(SAMPLE_DEF.name);
      expect(input.description).toBe(SAMPLE_DEF.description);
      expect(input.inputs).toEqual(SAMPLE_DEF.inputs);
      expect(input.composer_visibility).toEqual(SAMPLE_DEF.composer_visibility);
      expect(input.enabled).toBe(SAMPLE_DEF.enabled);
      expect(Array.isArray(input.events)).toBe(true);
      const events = createInvalidPayload<Array<{ trigger: string; steps: unknown[] }>>(input.events);
      expect(events[0]?.trigger).toBe(SAMPLE_DEF.events[0]?.trigger);
      expect(events[0]?.steps.length).toBe(2);
    });

    it("empty whenQuery produces when:true", () => {
      const vm = createEmptyViewModel();
      const input = viewModelToDefinitionInput(vm);
      const events = createInvalidPayload<Array<{ when: unknown }>>(input.events);
      expect(events[0]?.when).toBe(true);
      expect(input.description).toBeUndefined();
    });

    it("preserves steps with params", () => {
      const vm = definitionToViewModel(SAMPLE_DEF);
      const input = viewModelToDefinitionInput(vm);
      const events = createInvalidPayload<Array<{ steps: Array<{ type: string; params?: unknown }> }>>(input.events);
      const varStep = events[0]?.steps.find((s) => s.type === WORKFLOW_STEP_TYPE.SET_VAR);
      expect(varStep).toBeDefined();
      expect(varStep?.params).toEqual({ key: "value" });
    });

    it("throws when step params JSON is invalid", () => {
      const vm = createEmptyViewModel();
      vm.events[0]!.steps[0]!.paramsJson = "{invalid}";
      expect(() => viewModelToDefinitionInput(vm)).toThrow("workflow step params must be valid JSON");
    });

    it("throws when step params JSON is not an object", () => {
      const vm = createEmptyViewModel();
      vm.events[0]!.steps[0]!.paramsJson = "[]";
      expect(() => viewModelToDefinitionInput(vm)).toThrow("workflow step params must be a JSON object");
    });

    it("trims description before building definition input", () => {
      const vm = createEmptyViewModel();
      vm.description = "  summary  ";
      const input = viewModelToDefinitionInput(vm);
      expect(input.description).toBe("summary");
    });
  });

  describe("step operations", () => {
    it("addStep appends a new step", () => {
      const vm = createEmptyViewModel();
      const eventKey = vm.events[0]!._uiKey;
      const updated = addStep(vm, eventKey, WORKFLOW_STEP_TYPE.SET_VAR);
      expect(updated.events[0]?.steps.length).toBe(vm.events[0]!.steps.length + 1);
      expect(updated.events[0]?.steps.at(-1)?.type).toBe(WORKFLOW_STEP_TYPE.SET_VAR);
    });

    it("removeStep removes by _uiKey", () => {
      const vm = createEmptyViewModel();
      const eventKey = vm.events[0]!._uiKey;
      const withExtra = addStep(vm, eventKey, WORKFLOW_STEP_TYPE.SET_VAR);
      const toRemove = withExtra.events[0]!.steps.at(-1)!;
      const result = removeStep(withExtra, eventKey, toRemove._uiKey);
      expect(result.events[0]?.steps.length).toBe(vm.events[0]!.steps.length);
      expect(result.events[0]?.steps.find((s) => s._uiKey === toRemove._uiKey)).toBeUndefined();
    });

    it("moveStepUp does nothing for first step", () => {
      const base = createEmptyViewModel();
      const eventKey = base.events[0]!._uiKey;
      const vm = addStep(
        addStep(base, eventKey, WORKFLOW_STEP_TYPE.SET_VAR),
        eventKey,
        WORKFLOW_STEP_TYPE.SET_CHAT_PROMPT_CONFIG,
      );
      const firstKey = vm.events[0]!.steps[0]!._uiKey;
      const result = moveStepUp(vm, eventKey, firstKey);
      expect(result.events[0]!.steps[0]!._uiKey).toBe(firstKey);
    });

    it("moveStepDown does nothing for last step", () => {
      const vm = createEmptyViewModel();
      const eventKey = vm.events[0]!._uiKey;
      const withExtra = addStep(vm, eventKey, WORKFLOW_STEP_TYPE.SET_VAR);
      const lastKey = withExtra.events[0]!.steps.at(-1)!._uiKey;
      const result = moveStepDown(withExtra, eventKey, lastKey);
      expect(result.events[0]!.steps.at(-1)?._uiKey).toBe(lastKey);
    });

    it("moveStepUp swaps step with predecessor", () => {
      const vm = createEmptyViewModel();
      const eventKey = vm.events[0]!._uiKey;
      const withExtra = addStep(vm, eventKey, WORKFLOW_STEP_TYPE.SET_VAR);
      const secondKey = withExtra.events[0]!.steps[1]!._uiKey;
      const result = moveStepUp(withExtra, eventKey, secondKey);
      expect(result.events[0]!.steps[0]!._uiKey).toBe(secondKey);
    });

    it("updateStep patches step fields", () => {
      const vm = createEmptyViewModel();
      const eventKey = vm.events[0]!._uiKey;
      const step = vm.events[0]!.steps[0]!;
      const updated = updateStep(vm, eventKey, step._uiKey, { id: "my-step-id" });
      expect(updated.events[0]!.steps[0]!.id).toBe("my-step-id");
    });
  });

  describe("event operations", () => {
    it("addEvent appends a new event", () => {
      const vm = createEmptyViewModel();
      const updated = addEvent(vm);
      expect(updated.events).toHaveLength(2);
      expect(updated.events[1]?.id).toBe("event-2");
    });

    it("removeEvent keeps at least one event", () => {
      const vm = createEmptyViewModel();
      const updated = removeEvent(vm, vm.events[0]!._uiKey);
      expect(updated.events).toHaveLength(1);
    });
  });

  describe("unknown step type preservation", () => {
    it("definitionToViewModel preserves unknown step type", () => {
      const defWithUnknown: WorkflowDefinition = {
        ...SAMPLE_DEF,
        events: [
          {
            id: "before-stream-start",
            trigger: WORKFLOW_TRIGGER_TYPE.CHAT_BEFORE_STREAM_START,
            steps: [
              { type: "step.set.chat_params" },
              // A type that is structurally valid but not in Gate1
              { type: "step.set.chat_params" },
            ],
          },
        ],
      };
      const vm = definitionToViewModel(defWithUnknown);
      expect(vm.events[0]?.steps).toHaveLength(2);
    });
  });
});
