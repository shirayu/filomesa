import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildUserId, buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { WORKFLOW_DEFAULTS, WORKFLOW_STEP_TYPE, WORKFLOW_TRIGGER_TYPE } from "@/types/workflow/contracts.gen";
import type { WorkflowDefinition } from "./types";
import type { InvalidWorkflowRecord } from "./usecases";
import { createWorkflow, deleteWorkflow, listWorkflows, setWorkflowEnabled, updateWorkflow } from "./usecases";
import { useWorkflowManager } from "./useWorkflowManager";

vi.mock("./usecases", () => ({
  createWorkflow: vi.fn(),
  deleteWorkflow: vi.fn(),
  listWorkflows: vi.fn(),
  setWorkflowEnabled: vi.fn(),
  updateWorkflow: vi.fn(),
}));

const USER_ID = buildUserId();
const REVISION = "2026-11-13T00:00:00Z";

const workflow = (overrides: Partial<WorkflowDefinition> & { id: string; name?: string }): WorkflowDefinition => ({
  ...overrides,
  schema_version: 4,
  name: overrides.name ?? `Workflow ${overrides.id}`,
  enabled: overrides.enabled ?? true,
  events: overrides.events ?? [
    {
      id: "event-1",
      trigger: WORKFLOW_TRIGGER_TYPE.CHAT_BEFORE_STREAM_START,
      steps: [{ type: WORKFLOW_STEP_TYPE.SET_CHAT_PARAMS }],
    },
  ],
  execution_priority: overrides.execution_priority ?? WORKFLOW_DEFAULTS.EXECUTION_PRIORITY,
  on_error: "continue",
});

const invalidWorkflow = (id: string): InvalidWorkflowRecord => ({
  id: buildWorkflowId(id),
  enabled: false,
  error_code: "error.validation.fieldInvalid",
  reason: "invalid",
  raw_workflow_json: "{}",
});

describe("useWorkflowManager", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(listWorkflows).mockResolvedValue({ workflows: [], invalidWorkflows: [], workflowRevisions: new Map() });
  });

  it.each([undefined, null, "   "])("does not list workflows without a normalized user id: %s", async (rawUserId) => {
    const { result } = renderHook(() => useWorkflowManager(rawUserId));

    await waitFor(() => {
      expect(result.current.isLoadingWorkflows).toBe(false);
    });

    expect(result.current.userId).toBeNull();
    expect(result.current.canManage).toBe(false);
    expect(result.current.workflows).toEqual([]);
    expect(result.current.invalidWorkflows).toEqual([]);
    expect(listWorkflows).not.toHaveBeenCalled();
  });

  it("loads valid and invalid workflows and exposes loading state", async () => {
    let resolveList: (value: Awaited<ReturnType<typeof listWorkflows>>) => void = () => {};
    const loaded = workflow({ id: buildWorkflowId("00000000-0000-4000-8000-000000000001"), name: "Loaded" });
    const invalid = invalidWorkflow("00000000-0000-4000-8000-0000000000ff");
    vi.mocked(listWorkflows).mockReturnValue(
      new Promise((resolve) => {
        resolveList = resolve;
      }),
    );

    const { result } = renderHook(() => useWorkflowManager(` ${USER_ID} `));

    await waitFor(() => {
      expect(result.current.isLoadingWorkflows).toBe(true);
    });
    expect(result.current.userId).toBe(USER_ID);
    expect(result.current.canManage).toBe(true);

    await act(async () => {
      resolveList({
        workflows: [loaded],
        invalidWorkflows: [invalid],
        workflowRevisions: new Map([[loaded.id, REVISION]]),
      });
    });

    expect(listWorkflows).toHaveBeenCalledWith(USER_ID);
    expect(result.current.workflows).toEqual([loaded]);
    expect(result.current.invalidWorkflows).toEqual([invalid]);
    expect(result.current.isLoadingWorkflows).toBe(false);
  });

  it("updates local state after create, update, delete, and set enabled", async () => {
    const existing = workflow({ id: buildWorkflowId("00000000-0000-4000-8000-000000000001"), name: "Existing" });
    const invalid = invalidWorkflow("00000000-0000-4000-8000-000000000002");
    vi.mocked(listWorkflows).mockResolvedValue({
      workflows: [existing],
      invalidWorkflows: [invalid],
      workflowRevisions: new Map([[existing.id, REVISION]]),
    });
    const { result } = renderHook(() => useWorkflowManager(USER_ID));

    await waitFor(() => {
      expect(result.current.workflows).toEqual([existing]);
    });

    const created = workflow({ id: invalid.id, name: "Created from invalid" });
    vi.mocked(createWorkflow).mockResolvedValueOnce({ workflow: created, updatedAt: REVISION });
    await act(async () => {
      await result.current.createManagedWorkflow(created);
    });
    expect(createWorkflow).toHaveBeenCalledWith(USER_ID, created);
    expect(result.current.workflows).toEqual([existing, created]);
    expect(result.current.invalidWorkflows).toEqual([]);

    const updatedExisting = workflow({ id: existing.id, name: "Updated existing" });
    vi.mocked(updateWorkflow).mockResolvedValueOnce({ workflow: updatedExisting, updatedAt: "2026-11-13T00:01:00Z" });
    await act(async () => {
      await result.current.updateManagedWorkflow(existing.id, updatedExisting);
    });
    expect(result.current.workflows).toEqual([updatedExisting, created]);

    const disabled = { ...created, enabled: false };
    vi.mocked(setWorkflowEnabled).mockResolvedValueOnce({ workflow: disabled, updatedAt: REVISION });
    await act(async () => {
      await result.current.setManagedWorkflowEnabled(created.id, false);
    });
    expect(setWorkflowEnabled).toHaveBeenCalledWith(USER_ID, created.id, false, REVISION);
    expect(result.current.workflows).toEqual([updatedExisting, disabled]);

    vi.mocked(deleteWorkflow).mockResolvedValueOnce();
    await act(async () => {
      await result.current.deleteManagedWorkflow(disabled.id);
    });
    expect(deleteWorkflow).toHaveBeenCalledWith(USER_ID, disabled.id, REVISION);
    expect(result.current.workflows).toEqual([updatedExisting]);
  });

  it("throws a clear error when CRUD methods are called without a user id", async () => {
    const { result } = renderHook(() => useWorkflowManager(null));

    await expect(result.current.createManagedWorkflow({})).rejects.toThrow("workflow user_id is not available");
    await expect(result.current.updateManagedWorkflow(buildWorkflowId("workflow-1"), {})).rejects.toThrow(
      "workflow user_id is not available",
    );
    await expect(result.current.deleteManagedWorkflow(buildWorkflowId("workflow-1"))).rejects.toThrow(
      "workflow user_id is not available",
    );
    await expect(result.current.setManagedWorkflowEnabled(buildWorkflowId("workflow-1"), true)).rejects.toThrow(
      "workflow user_id is not available",
    );
  });
});
