import { beforeEach, describe, expect, it, vi } from "vitest";
import { parseWorkflowId } from "@/types/semantic-types.gen";
import type { WorkflowDefinition } from "./types";
import { createWorkflow, deleteWorkflow, listWorkflows, setWorkflowEnabled } from "./usecases";
import { createWorkflowInput, TEST_WORKFLOW_IDS, USER_ID } from "./usecases.test-helpers";

const store = new Map<string, WorkflowDefinition>();
const revision = "2026-11-13T00:00:00Z";

vi.mock("@/types/api", () => ({
  listUserWorkflowsApiWorkflowsGet: vi.fn(async () => ({
    data: {
      workflows: [...store.values()].map((workflow) => ({ workflow, updated_at: revision })),
      invalid_workflows: [],
    },
  })),
  createUserWorkflowApiWorkflowsPost: vi.fn(async ({ body }: { body: { workflow: WorkflowDefinition } }) => {
    store.set(body.workflow.id, body.workflow);
    return { data: { workflow: body.workflow, updated_at: revision } };
  }),
  updateUserWorkflowApiWorkflowsWorkflowIdPut: vi.fn(),
  deleteUserWorkflowApiWorkflowsWorkflowIdDelete: vi.fn(async ({ path }: { path: { workflow_id: string } }) => {
    store.delete(path.workflow_id);
    return { data: { success: true } };
  }),
  setUserWorkflowEnabledApiWorkflowsWorkflowIdEnabledPatch: vi.fn(
    async ({ path, body }: { path: { workflow_id: string }; body: { enabled: boolean } }) => {
      const workflow = store.get(path.workflow_id);
      if (!workflow) throw new Error("workflow missing");
      const updated = { ...workflow, enabled: body.enabled };
      store.set(path.workflow_id, updated);
      return { data: { workflow: updated, updated_at: revision } };
    },
  ),
}));

describe("workflow revision mutations", () => {
  beforeEach(() => store.clear());

  it("sends the read revision when changing enabled state and deleting", async () => {
    await createWorkflow(USER_ID, createWorkflowInput(TEST_WORKFLOW_IDS.TOGGLE_TARGET));
    const workflowId = parseWorkflowId(TEST_WORKFLOW_IDS.TOGGLE_TARGET);

    const result = await setWorkflowEnabled(USER_ID, workflowId, false, revision);
    expect(result.workflow.enabled).toBe(false);
    await deleteWorkflow(USER_ID, workflowId, revision);

    await expect(listWorkflows(USER_ID)).resolves.toMatchObject({ workflows: [], invalidWorkflows: [] });
  });
});
