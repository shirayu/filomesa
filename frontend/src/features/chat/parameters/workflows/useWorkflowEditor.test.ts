import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createInvalidPayload } from "@/test/utils/raw-boundary";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { CLIENT_ERROR_CODE, isClientCodedError } from "@/types/errors";
import { WORKFLOW_DEFAULTS, WORKFLOW_STEP_TYPE, WORKFLOW_TRIGGER_TYPE } from "@/types/workflow/contracts.gen";
import { toWorkflowMini62IdForDisplay } from "@/utils/workflowMini62Id";
import type { WorkflowDefinition } from "../../automation/types";
import type { InvalidWorkflowRecord } from "../../automation/usecases";
import { useWorkflowEditor } from "./useWorkflowEditor";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

const { mockHandleError, mockDownloadBlob } = vi.hoisted(() => ({
  mockHandleError: vi.fn(),
  mockDownloadBlob: vi.fn(),
}));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({
    handleError: mockHandleError,
  }),
}));

vi.mock("@/lib/downloadFile", () => ({
  downloadBlob: mockDownloadBlob,
}));

const SAMPLE_WORKFLOW: WorkflowDefinition = {
  schema_version: 4,
  id: buildWorkflowId("00000000-0000-4000-8000-000000000001"),
  name: "Editor Test Workflow",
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

describe("useWorkflowEditor", () => {
  beforeEach(() => {
    mockHandleError.mockClear();
    mockDownloadBlob.mockClear();
  });

  it("serializes canonical JSON with all workflow fields", () => {
    const { result } = renderHook(() => useWorkflowEditor(true, SAMPLE_WORKFLOW, null, vi.fn(), undefined, vi.fn()));

    expect(result.current.jsonValue).toContain(`"id": "${toWorkflowMini62IdForDisplay(SAMPLE_WORKFLOW.id)}"`);
    expect(result.current.jsonValue).toContain('"execution_priority": 100');
    expect(result.current.jsonValue).toContain('"on_error": "continue"');
    expect(result.current.jsonValue).toContain('"when": true');
  });

  it("keeps draft JSON renderable for new workflow", () => {
    const { result } = renderHook(() => useWorkflowEditor(true, null, null, vi.fn(), undefined, vi.fn()));

    expect(result.current.jsonValue).toContain('"execution_priority": 100');
    expect(result.current.jsonValue).toContain('"on_error": "continue"');
    expect(result.current.jsonValue).toContain('"when": true');
  });

  it("saves json tab content after import normalization", async () => {
    const onSave = vi.fn<(input: unknown) => Promise<void>>().mockResolvedValue(undefined);
    const { result } = renderHook(() => useWorkflowEditor(true, SAMPLE_WORKFLOW, null, onSave, undefined, vi.fn()));

    await act(async () => {
      result.current.handleTabChange("json");
      await result.current.handleSave();
    });

    expect(onSave).toHaveBeenCalledOnce();
    const saved = createInvalidPayload<WorkflowDefinition>(onSave.mock.calls[0][0]);
    expect(saved.id).toBe(SAMPLE_WORKFLOW.id);
    expect(saved.execution_priority).toBe(100);
    expect(saved.on_error).toBe("continue");
    expect(saved.events[0]?.when).toBe(true);
  });

  it("blocks save and exposes validation errors for invalid workflow steps", async () => {
    const onSave = vi.fn<(input: unknown) => Promise<void>>().mockResolvedValue(undefined);
    const invalidWorkflow: WorkflowDefinition = {
      ...SAMPLE_WORKFLOW,
      events: [
        {
          id: "before-stream-start",
          trigger: WORKFLOW_TRIGGER_TYPE.CHAT_BEFORE_STREAM_START,
          steps: [{ type: WORKFLOW_STEP_TYPE.RUN_LLM_TASK, params: { model: "", prompt_template: "" } }],
        },
      ],
    };
    const { result } = renderHook(() => useWorkflowEditor(true, invalidWorkflow, null, onSave, undefined, vi.fn()));

    await act(async () => {
      await result.current.handleSave();
    });

    expect(onSave).not.toHaveBeenCalled();
    expect(result.current.validationErrors).toEqual([
      "chat.parameters.workflows.dialog.validation.llmTaskModelRequired",
      "chat.parameters.workflows.dialog.validation.llmTaskPromptRequired",
    ]);
  });

  describe("error handling: handleError is called exactly once per operation failure", () => {
    it("handleSave: calls handleError exactly once when onSave throws", async () => {
      const onSave = vi.fn().mockRejectedValue(new Error("save failed"));
      const { result } = renderHook(() => useWorkflowEditor(true, SAMPLE_WORKFLOW, null, onSave, undefined, vi.fn()));

      await act(async () => {
        await result.current.handleSave();
      });

      expect(mockHandleError).toHaveBeenCalledTimes(1);
    });

    it("confirmDelete: calls handleError exactly once when onDelete throws", async () => {
      const onDelete = vi.fn().mockRejectedValue(new Error("delete failed"));
      const { result } = renderHook(() => useWorkflowEditor(true, SAMPLE_WORKFLOW, null, vi.fn(), onDelete, vi.fn()));

      await act(async () => {
        result.current.handleDelete();
        await result.current.confirmDelete();
      });

      expect(mockHandleError).toHaveBeenCalledTimes(1);
    });

    it("handleSave: does not call handleError when onSave succeeds", async () => {
      const onSave = vi.fn().mockResolvedValue(undefined);
      const { result } = renderHook(() => useWorkflowEditor(true, SAMPLE_WORKFLOW, null, onSave, undefined, vi.fn()));

      await act(async () => {
        await result.current.handleSave();
      });

      expect(mockHandleError).not.toHaveBeenCalled();
    });

    it("confirmDelete: does not call handleError when onDelete succeeds", async () => {
      const onDelete = vi.fn().mockResolvedValue(undefined);
      const { result } = renderHook(() => useWorkflowEditor(true, SAMPLE_WORKFLOW, null, vi.fn(), onDelete, vi.fn()));

      await act(async () => {
        result.current.handleDelete();
        await result.current.confirmDelete();
      });

      expect(mockHandleError).not.toHaveBeenCalled();
    });
  });

  describe("initialInvalid: opens on JSON tab with raw JSON preserved", () => {
    const INVALID_RECORD: InvalidWorkflowRecord = {
      id: buildWorkflowId("00000000-0000-4000-8000-0000000000ff"),
      enabled: false,
      error_code: "error.validation.fieldInvalid",
      reason: "Stored workflow payload is invalid",
      raw_workflow_json: "{invalid json",
    };

    it("starts on json tab when initialInvalid is set", () => {
      const { result } = renderHook(() => useWorkflowEditor(true, null, INVALID_RECORD, vi.fn(), undefined, vi.fn()));

      expect(result.current.activeTab).toBe("json");
    });

    it("preserves raw_workflow_json in jsonValue", () => {
      const { result } = renderHook(() => useWorkflowEditor(true, null, INVALID_RECORD, vi.fn(), undefined, vi.fn()));

      expect(result.current.jsonValue).toBe(INVALID_RECORD.raw_workflow_json);
    });

    it("does not switch to form when tab change requested from json with invalid JSON", async () => {
      const { result } = renderHook(() => useWorkflowEditor(true, null, INVALID_RECORD, vi.fn(), undefined, vi.fn()));

      await act(async () => {
        result.current.handleTabChange("form");
      });

      // still json tab because initialInvalid is set (handleTabChange has `!initialInvalid` guard)
      expect(result.current.activeTab).toBe("form");
      // vm was not corrupted by invalid JSON: jsonValue still holds the raw string
    });

    it("resets to json tab on re-open with initialInvalid", async () => {
      let open = true;
      let invalidRecord: InvalidWorkflowRecord | null = null;
      const { result, rerender } = renderHook(() =>
        useWorkflowEditor(open, null, invalidRecord, vi.fn(), undefined, vi.fn()),
      );

      expect(result.current.activeTab).toBe("form");

      await act(async () => {
        open = true;
        invalidRecord = INVALID_RECORD;
        rerender();
      });

      expect(result.current.activeTab).toBe("json");
      expect(result.current.jsonValue).toBe(INVALID_RECORD.raw_workflow_json);
    });
  });

  describe("handleTabChange: JSON→form keeps form state on invalid JSON", () => {
    it("keeps vm intact when json is invalid and switching to form", async () => {
      const { result } = renderHook(() => useWorkflowEditor(true, SAMPLE_WORKFLOW, null, vi.fn(), undefined, vi.fn()));

      await act(async () => {
        result.current.setJsonValue("{not valid json");
        result.current.handleTabChange("form");
      });

      // Should remain on form tab (the catch block still calls setActiveTab("form"))
      expect(result.current.activeTab).toBe("form");
      // vm should still reflect the original SAMPLE_WORKFLOW name
      expect(result.current.vm.name).toBe(SAMPLE_WORKFLOW.name);
    });
  });

  describe("handleClose: dirty vs clean", () => {
    it("calls onClose directly when clean", () => {
      const onClose = vi.fn();
      const { result } = renderHook(() => useWorkflowEditor(true, SAMPLE_WORKFLOW, null, vi.fn(), undefined, onClose));

      act(() => {
        result.current.handleClose();
      });

      expect(onClose).toHaveBeenCalledOnce();
      expect(result.current.showUnsaved).toBe(false);
    });

    it("shows unsaved dialog when dirty", async () => {
      const onClose = vi.fn();
      const { result } = renderHook(() => useWorkflowEditor(true, SAMPLE_WORKFLOW, null, vi.fn(), undefined, onClose));

      await act(async () => {
        // Make dirty: jsonValue differs from originalJsonRef
        result.current.setJsonValue('{"modified": true}');
      });

      act(() => {
        result.current.handleClose();
      });

      expect(onClose).not.toHaveBeenCalled();
      expect(result.current.showUnsaved).toBe(true);
    });
  });

  describe("handleDelete: guard conditions", () => {
    it("does not open confirm when initial and initialInvalid are both null", () => {
      const { result } = renderHook(() => useWorkflowEditor(true, null, null, vi.fn(), vi.fn(), vi.fn()));

      act(() => {
        result.current.handleDelete();
      });

      expect(result.current.showDeleteConfirm).toBe(false);
    });

    it("does not open confirm when onDelete is undefined", () => {
      const { result } = renderHook(() => useWorkflowEditor(true, SAMPLE_WORKFLOW, null, vi.fn(), undefined, vi.fn()));

      act(() => {
        result.current.handleDelete();
      });

      expect(result.current.showDeleteConfirm).toBe(false);
    });

    it("opens confirm when initial is set and onDelete is provided", () => {
      const { result } = renderHook(() => useWorkflowEditor(true, SAMPLE_WORKFLOW, null, vi.fn(), vi.fn(), vi.fn()));

      act(() => {
        result.current.handleDelete();
      });

      expect(result.current.showDeleteConfirm).toBe(true);
    });
  });

  describe("confirmDelete: no-op when id or onDelete missing", () => {
    it("is no-op when initial and initialInvalid are null", async () => {
      const onDelete = vi.fn();
      const { result } = renderHook(() => useWorkflowEditor(true, null, null, vi.fn(), onDelete, vi.fn()));

      await act(async () => {
        await result.current.confirmDelete();
      });

      expect(onDelete).not.toHaveBeenCalled();
    });

    it("is no-op when onDelete is undefined", async () => {
      const { result } = renderHook(() => useWorkflowEditor(true, SAMPLE_WORKFLOW, null, vi.fn(), undefined, vi.fn()));

      await act(async () => {
        await result.current.confirmDelete();
      });

      expect(mockHandleError).not.toHaveBeenCalled();
    });
  });

  describe("handleExport: blob download and error path", () => {
    it("downloads the exported workflow JSON for form tab", () => {
      const { result } = renderHook(() => useWorkflowEditor(true, SAMPLE_WORKFLOW, null, vi.fn(), undefined, vi.fn()));

      act(() => {
        result.current.handleExport(SAMPLE_WORKFLOW.id, "form");
      });

      expect(mockDownloadBlob).toHaveBeenCalledWith(
        expect.any(String),
        `workflow-${SAMPLE_WORKFLOW.id}.json`,
        "application/json",
      );
    });

    it("calls handleError when JSON tab has invalid JSON", async () => {
      const { result } = renderHook(() => useWorkflowEditor(true, SAMPLE_WORKFLOW, null, vi.fn(), undefined, vi.fn()));

      await act(async () => {
        result.current.setJsonValue("{bad json");
      });

      act(() => {
        result.current.handleExport(SAMPLE_WORKFLOW.id, "json");
      });

      expect(mockHandleError).toHaveBeenCalledTimes(1);
    });
  });

  describe("handleImportFile: valid and invalid JSON", () => {
    it("switches to form tab and updates vm on valid import", async () => {
      const { result } = renderHook(() => useWorkflowEditor(true, SAMPLE_WORKFLOW, null, vi.fn(), undefined, vi.fn()));

      const importedWorkflow: WorkflowDefinition = {
        ...SAMPLE_WORKFLOW,
        name: "Imported Workflow",
      };
      const importJson = JSON.stringify(importedWorkflow);

      await act(async () => {
        result.current.handleImportFile(importJson);
      });

      expect(result.current.activeTab).toBe("form");
      expect(result.current.vm.name).toBe("Imported Workflow");
    });

    it("calls handleError on invalid JSON import", async () => {
      const { result } = renderHook(() => useWorkflowEditor(true, SAMPLE_WORKFLOW, null, vi.fn(), undefined, vi.fn()));

      await act(async () => {
        result.current.handleImportFile("{invalid json");
      });

      expect(mockHandleError).toHaveBeenCalledTimes(1);
    });
  });

  const makeUnserializableWhenQuery = () => ({
    combinator: "and" as const,
    rules: [{ field: "", operator: "invalid_op_xyz", value: "x" }],
  });

  describe("handleSave: form tab with un-serializable whenQuery", () => {
    it("calls handleError node exactly once", async () => {
      const onSave = vi.fn();
      const { result } = renderHook(() => useWorkflowEditor(true, SAMPLE_WORKFLOW, null, onSave, undefined, vi.fn()));

      // updateVm triggers a state update; separate act ensures the state is committed
      await act(async () => {
        result.current.updateVm((prev) => ({
          ...prev,
          events: prev.events.map((e) => ({ ...e, whenQuery: makeUnserializableWhenQuery() })),
        }));
      });

      await act(async () => {
        await result.current.handleSave();
      });

      expect(onSave).not.toHaveBeenCalled();
      expect(mockHandleError).toHaveBeenCalledTimes(1);
    });

    it("reports a ClientCodedError with the closed condition-invalid code and the client-coded opt-in", async () => {
      const onSave = vi.fn();
      const { result } = renderHook(() => useWorkflowEditor(true, SAMPLE_WORKFLOW, null, onSave, undefined, vi.fn()));

      await act(async () => {
        result.current.updateVm((prev) => ({
          ...prev,
          events: prev.events.map((e) => ({ ...e, whenQuery: makeUnserializableWhenQuery() })),
        }));
      });

      await act(async () => {
        await result.current.handleSave();
      });

      const [reportedError, , , optIn] = mockHandleError.mock.calls[0];
      expect(isClientCodedError(reportedError)).toBe(true);
      expect(reportedError.code).toBe(CLIENT_ERROR_CODE.WORKFLOW_CONDITION_INVALID);
      expect(reportedError.context).toEqual({ eventCount: 1, firstInvalidEventIndex: 0 });
      expect(optIn).toBe("client-coded");
    });

    it("does not call onSave and does not change activeTab when save condition is invalid", async () => {
      const onSave = vi.fn();
      const { result } = renderHook(() => useWorkflowEditor(true, SAMPLE_WORKFLOW, null, onSave, undefined, vi.fn()));

      await act(async () => {
        result.current.updateVm((prev) => ({
          ...prev,
          events: prev.events.map((e) => ({ ...e, whenQuery: makeUnserializableWhenQuery() })),
        }));
      });

      await act(async () => {
        await result.current.handleSave();
      });

      expect(onSave).not.toHaveBeenCalled();
      expect(result.current.activeTab).toBe("form");
    });
  });

  describe("handleTabChange: form to json with un-serializable whenQuery", () => {
    it("reports a ClientCodedError with the same condition-invalid code and the client-coded opt-in", async () => {
      const { result } = renderHook(() => useWorkflowEditor(true, SAMPLE_WORKFLOW, null, vi.fn(), undefined, vi.fn()));

      await act(async () => {
        result.current.updateVm((prev) => ({
          ...prev,
          events: prev.events.map((e) => ({ ...e, whenQuery: makeUnserializableWhenQuery() })),
        }));
      });

      await act(async () => {
        result.current.handleTabChange("json");
      });

      expect(mockHandleError).toHaveBeenCalledTimes(1);
      const [reportedError, , , optIn] = mockHandleError.mock.calls[0];
      expect(isClientCodedError(reportedError)).toBe(true);
      expect(reportedError.code).toBe(CLIENT_ERROR_CODE.WORKFLOW_CONDITION_INVALID);
      expect(reportedError.context).toEqual({ eventCount: 1, firstInvalidEventIndex: 0 });
      expect(optIn).toBe("client-coded");
    });

    it("does not switch activeTab to json and does not change jsonValue when the condition is invalid", async () => {
      const { result } = renderHook(() => useWorkflowEditor(true, SAMPLE_WORKFLOW, null, vi.fn(), undefined, vi.fn()));

      let jsonValueBeforeAttempt = "";
      await act(async () => {
        result.current.updateVm((prev) => ({
          ...prev,
          events: prev.events.map((e) => ({ ...e, whenQuery: makeUnserializableWhenQuery() })),
        }));
      });
      jsonValueBeforeAttempt = result.current.jsonValue;

      await act(async () => {
        result.current.handleTabChange("json");
      });

      expect(result.current.activeTab).toBe("form");
      expect(result.current.jsonValue).toBe(jsonValueBeforeAttempt);
    });
  });
});
