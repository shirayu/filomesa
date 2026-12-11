import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { WORKFLOW_DEFAULTS, WORKFLOW_STEP_TYPE, WORKFLOW_TRIGGER_TYPE } from "@/types/workflow/contracts.gen";
import type { WorkflowDefinition } from "../../automation/types";
import { useWorkflowEditor } from "./useWorkflowEditor";

const { conversionFailure, mockHandleError } = vi.hoisted(() => ({
  conversionFailure: { value: false },
  mockHandleError: vi.fn(),
}));

vi.mock("react-i18next", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock("@/hooks/api/useApiErrorHandler", () => ({ useApiErrorHandler: () => ({ handleError: mockHandleError }) }));
vi.mock("./workflowEditorViewModel", async (importOriginal) => {
  const actual = await importOriginal<typeof import("./workflowEditorViewModel")>();
  return {
    ...actual,
    viewModelToDefinitionInput: (vm: Parameters<typeof actual.viewModelToDefinitionInput>[0]) => {
      if (conversionFailure.value) {
        conversionFailure.value = false;
        throw new Error("workflow step params must be valid JSON");
      }
      return actual.viewModelToDefinitionInput(vm);
    },
  };
});

const SAMPLE_WORKFLOW: WorkflowDefinition = {
  schema_version: 4,
  id: buildWorkflowId("00000000-0000-4000-8000-000000000001"),
  name: "Editor Error Handling Workflow",
  enabled: true,
  events: [
    {
      id: "before-stream-start",
      trigger: WORKFLOW_TRIGGER_TYPE.CHAT_BEFORE_STREAM_START,
      when: true,
      steps: [{ type: WORKFLOW_STEP_TYPE.SET_CHAT_PARAMS }],
    },
  ],
  execution_priority: WORKFLOW_DEFAULTS.EXECUTION_PRIORITY,
  on_error: "continue",
};

describe("useWorkflowEditor error handling", () => {
  beforeEach(() => {
    conversionFailure.value = false;
    mockHandleError.mockClear();
  });

  it("reports generic form-to-JSON conversion failures through the existing error handler", async () => {
    const { result } = renderHook(() => useWorkflowEditor(true, SAMPLE_WORKFLOW, null, vi.fn(), undefined, vi.fn()));

    conversionFailure.value = true;

    await act(async () => {
      result.current.handleTabChange("json");
    });

    expect(mockHandleError).toHaveBeenCalledWith(
      expect.objectContaining({ message: "workflow step params must be valid JSON" }),
      "chat.parameters.workflows.saveFailed",
    );
    expect(result.current.activeTab).toBe("json");
  });
});
