import { beforeEach, describe, expect, it, vi } from "vitest";
import { VALIDATION_ERROR_CODE } from "@/types/api/contracts.gen";
import { createWorkflow, listWorkflows } from "./usecases";
import { createWorkflowInput, TEST_WORKFLOW_IDS, USER_ID } from "./usecases.test-helpers";

type StoredWorkflow = {
  id: string;
  enabled: boolean;
  schema_version: number;
  [key: string]: unknown;
};

const store = new Map<string, StoredWorkflow>();

vi.mock("@/types/api", () => ({
  listUserWorkflowsApiWorkflowsGet: vi.fn(async () => ({
    data: {
      workflows: Array.from(store.values())
        .filter((workflow) => workflow.schema_version === 4)
        .map((workflow) => ({ workflow, updated_at: "2026-11-13T00:00:00Z" })),
      invalid_workflows: Array.from(store.values())
        .filter((workflow) => workflow.schema_version !== 4)
        .map((workflow) => ({
          id: workflow.id,
          enabled: workflow.enabled,
          error_code: VALIDATION_ERROR_CODE.FIELD_INVALID,
          reason: "schema_version must be 4",
          raw_workflow_json: JSON.stringify(workflow),
        })),
    },
  })),
  createUserWorkflowApiWorkflowsPost: vi.fn(async ({ body }: { body: { workflow: StoredWorkflow } }) => {
    const workflow = body.workflow;
    store.set(workflow.id, workflow);
    return { data: { workflow } };
  }),
  updateUserWorkflowApiWorkflowsWorkflowIdPut: vi.fn(),
  deleteUserWorkflowApiWorkflowsWorkflowIdDelete: vi.fn(),
  setUserWorkflowEnabledApiWorkflowsWorkflowIdEnabledPatch: vi.fn(),
}));

describe("automation usecases schema_version", () => {
  beforeEach(() => {
    store.clear();
  });

  it("rejects schema_version other than 4 on create", async () => {
    await expect(
      createWorkflow(
        USER_ID,
        createWorkflowInput(TEST_WORKFLOW_IDS.INVALID_SCHEMA, {
          schema_version: 1,
        }),
      ),
    ).rejects.toThrow("schema_version must be 4");
  });

  it("returns unsupported schema_version entries as invalid workflows", async () => {
    const supported = createWorkflowInput(TEST_WORKFLOW_IDS.SUPPORTED_V1, { schema_version: 4 });
    const unsupported = createWorkflowInput(TEST_WORKFLOW_IDS.UNSUPPORTED_V2, { schema_version: 1 });
    store.set(TEST_WORKFLOW_IDS.SUPPORTED_V1, {
      ...supported,
      id: TEST_WORKFLOW_IDS.SUPPORTED_V1,
      enabled: true,
      schema_version: 4,
    });
    store.set(TEST_WORKFLOW_IDS.UNSUPPORTED_V2, {
      ...unsupported,
      id: TEST_WORKFLOW_IDS.UNSUPPORTED_V2,
      enabled: true,
      schema_version: 1,
    });

    await expect(listWorkflows(USER_ID)).resolves.toMatchObject({
      workflows: [{ id: TEST_WORKFLOW_IDS.SUPPORTED_V1 }],
      invalidWorkflows: [{ id: TEST_WORKFLOW_IDS.UNSUPPORTED_V2, reason: "schema_version must be 4" }],
    });
  });
});
