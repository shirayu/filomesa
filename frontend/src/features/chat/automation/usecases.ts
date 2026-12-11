import { apiClient } from "@/lib/api-client";
import {
  createUserWorkflowApiWorkflowsPost,
  deleteUserWorkflowApiWorkflowsWorkflowIdDelete,
  listUserWorkflowsApiWorkflowsGet,
  setUserWorkflowEnabledApiWorkflowsWorkflowIdEnabledPatch,
  updateUserWorkflowApiWorkflowsWorkflowIdPut,
} from "@/types/api";
import type { ErrorCode } from "@/types/api/contracts.gen";
import type { InvalidUserWorkflowResponse, UserWorkflowResponse } from "@/types/api/types.gen";
import { parseErrorCode } from "@/types/errors";
import { parseWorkflowId, type UserId, type WorkflowId } from "@/types/semantic-types.gen";
import { WORKFLOW_USECASE_ERROR_CODE } from "@/types/workflow/contracts.gen";

import type { WorkflowDefinition } from "./types";
import { WorkflowUseCaseError } from "./usecases.error";
import { assertUserId, normalizeWorkflowDefinition } from "./usecases.validation";

export { WorkflowUseCaseError };

const extractWorkflow = (value: UserWorkflowResponse, indexHint: string): WorkflowDefinition => {
  if (!value || typeof value !== "object" || !("workflow" in value)) {
    throw new WorkflowUseCaseError(
      WORKFLOW_USECASE_ERROR_CODE.STORAGE_CORRUPTED,
      `workflow response is invalid: ${indexHint}`,
    );
  }

  return normalizeWorkflowDefinition(value.workflow);
};

export interface InvalidWorkflowRecord {
  id: WorkflowId;
  enabled: boolean;
  error_code: ErrorCode;
  reason: string;
  raw_workflow_json: string;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface ListWorkflowsResult {
  workflows: WorkflowDefinition[];
  invalidWorkflows: InvalidWorkflowRecord[];
  workflowRevisions: Map<WorkflowId, string>;
}

export interface WorkflowMutationResult {
  workflow: WorkflowDefinition;
  updatedAt: string;
}

const extractWorkflowMutation = (value: UserWorkflowResponse, indexHint: string): WorkflowMutationResult => {
  if (!value || typeof value !== "object" || typeof value.updated_at !== "string") {
    throw new WorkflowUseCaseError(
      WORKFLOW_USECASE_ERROR_CODE.STORAGE_CORRUPTED,
      `workflow revision is invalid: ${indexHint}`,
    );
  }
  return { workflow: extractWorkflow(value, indexHint), updatedAt: value.updated_at };
};

const extractInvalidWorkflow = (value: InvalidUserWorkflowResponse, indexHint: string): InvalidWorkflowRecord => {
  if (!value || typeof value !== "object") {
    throw new WorkflowUseCaseError(
      WORKFLOW_USECASE_ERROR_CODE.STORAGE_CORRUPTED,
      `invalid workflow response is invalid: ${indexHint}`,
    );
  }

  const candidate = value as Record<string, unknown>;
  const errorCode = parseErrorCode(candidate.error_code);
  if (
    typeof candidate.id !== "string" ||
    typeof candidate.enabled !== "boolean" ||
    errorCode === null ||
    typeof candidate.reason !== "string" ||
    typeof candidate.raw_workflow_json !== "string"
  ) {
    throw new WorkflowUseCaseError(
      WORKFLOW_USECASE_ERROR_CODE.STORAGE_CORRUPTED,
      `invalid workflow response shape is invalid: ${indexHint}`,
    );
  }

  return {
    id: parseWorkflowId(candidate.id),
    enabled: candidate.enabled,
    error_code: errorCode,
    reason: candidate.reason,
    raw_workflow_json: candidate.raw_workflow_json,
    created_at: typeof candidate.created_at === "string" || candidate.created_at === null ? candidate.created_at : null,
    updated_at: typeof candidate.updated_at === "string" || candidate.updated_at === null ? candidate.updated_at : null,
  };
};

export const listWorkflows = async (userId: UserId): Promise<ListWorkflowsResult> => {
  assertUserId(userId);
  const response = await listUserWorkflowsApiWorkflowsGet({ client: apiClient });
  const workflows = response.data?.workflows;
  if (!Array.isArray(workflows)) {
    throw new WorkflowUseCaseError(WORKFLOW_USECASE_ERROR_CODE.STORAGE_CORRUPTED, "workflows payload is invalid");
  }
  const invalidWorkflows = response.data?.invalid_workflows;
  if (invalidWorkflows !== undefined && !Array.isArray(invalidWorkflows)) {
    throw new WorkflowUseCaseError(
      WORKFLOW_USECASE_ERROR_CODE.STORAGE_CORRUPTED,
      "invalid_workflows payload is invalid",
    );
  }

  const extracted = workflows.map((workflow, index) => extractWorkflowMutation(workflow, `index=${index}`));
  return {
    workflows: extracted.map(({ workflow }) => workflow),
    invalidWorkflows: (invalidWorkflows ?? []).map((workflow, index) =>
      extractInvalidWorkflow(workflow, `invalid_index=${index}`),
    ),
    workflowRevisions: new Map(extracted.map(({ workflow, updatedAt }) => [workflow.id, updatedAt])),
  };
};

export const createWorkflow = async (userId: UserId, input: unknown): Promise<WorkflowMutationResult> => {
  assertUserId(userId);
  const next = normalizeWorkflowDefinition(input);
  const response = await createUserWorkflowApiWorkflowsPost({
    client: apiClient,
    body: { workflow: next },
  });
  const created = response.data;
  if (!created) {
    throw new WorkflowUseCaseError(WORKFLOW_USECASE_ERROR_CODE.STORAGE_CORRUPTED, "create response is empty");
  }

  return extractWorkflowMutation(created, `id=${next.id}`);
};

export const updateWorkflow = async (
  userId: UserId,
  workflowId: WorkflowId,
  input: unknown,
  expectedUpdatedAt: string,
): Promise<WorkflowMutationResult> => {
  assertUserId(userId);
  const next = normalizeWorkflowDefinition(input);
  const response = await updateUserWorkflowApiWorkflowsWorkflowIdPut({
    client: apiClient,
    path: { workflow_id: workflowId },
    body: { workflow: next, expected_updated_at: expectedUpdatedAt },
  });
  const updated = response.data;
  if (!updated) {
    throw new WorkflowUseCaseError(WORKFLOW_USECASE_ERROR_CODE.STORAGE_CORRUPTED, "update response is empty");
  }

  return extractWorkflowMutation(updated, `id=${workflowId}`);
};

export const deleteWorkflow = async (
  userId: UserId,
  workflowId: WorkflowId,
  expectedUpdatedAt: string,
): Promise<void> => {
  assertUserId(userId);
  await deleteUserWorkflowApiWorkflowsWorkflowIdDelete({
    client: apiClient,
    path: { workflow_id: workflowId },
    body: { expected_updated_at: expectedUpdatedAt },
  });
};

export const setWorkflowEnabled = async (
  userId: UserId,
  workflowId: WorkflowId,
  enabled: boolean,
  expectedUpdatedAt: string,
): Promise<WorkflowMutationResult> => {
  assertUserId(userId);
  const response = await setUserWorkflowEnabledApiWorkflowsWorkflowIdEnabledPatch({
    client: apiClient,
    path: { workflow_id: workflowId },
    body: { enabled, expected_updated_at: expectedUpdatedAt },
  });
  const updated = response.data;
  if (!updated) {
    throw new WorkflowUseCaseError(WORKFLOW_USECASE_ERROR_CODE.STORAGE_CORRUPTED, "set-enabled response is empty");
  }

  return extractWorkflowMutation(updated, `id=${workflowId}`);
};

export type { WorkflowId };
