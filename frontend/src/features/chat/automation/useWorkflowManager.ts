import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { parseUserId, type UserId, type WorkflowId } from "@/types/semantic-types.gen";
import type { WorkflowDefinition } from "./types";
import {
  createWorkflow,
  deleteWorkflow,
  type InvalidWorkflowRecord,
  listWorkflows,
  setWorkflowEnabled,
  updateWorkflow,
} from "./usecases";

interface UseWorkflowManagerResult {
  workflows: WorkflowDefinition[];
  invalidWorkflows: InvalidWorkflowRecord[];
  userId: UserId | null;
  canManage: boolean;
  isLoadingWorkflows: boolean;
  reloadWorkflows: () => Promise<void>;
  createManagedWorkflow: (input: unknown) => Promise<WorkflowDefinition>;
  updateManagedWorkflow: (workflowId: WorkflowId, input: unknown) => Promise<WorkflowDefinition>;
  deleteManagedWorkflow: (workflowId: WorkflowId) => Promise<void>;
  setManagedWorkflowEnabled: (workflowId: WorkflowId, enabled: boolean) => Promise<WorkflowDefinition>;
  getWorkflowRevision: (workflowId: WorkflowId) => string | null;
}

const normalizeUserId = (userId?: string | null): UserId | null => {
  if (typeof userId !== "string") {
    return null;
  }

  const trimmed = userId.trim();
  return trimmed.length > 0 ? parseUserId(trimmed) : null;
};

// lint: primitive-type-exempt - workflow-run correlation identifier
export const useWorkflowManager = (rawUserId?: string | null): UseWorkflowManagerResult => {
  const userId = useMemo(() => normalizeUserId(rawUserId), [rawUserId]);
  const canManage = userId !== null;
  const [workflows, setWorkflows] = useState<WorkflowDefinition[]>([]);
  const [invalidWorkflows, setInvalidWorkflows] = useState<InvalidWorkflowRecord[]>([]);
  const [isLoadingWorkflows, setIsLoadingWorkflows] = useState(false);
  const workflowRevisions = useRef(new Map<WorkflowId, string>());

  const reloadWorkflows = useCallback(async () => {
    if (!userId) {
      setWorkflows((current) => (current.length === 0 ? current : []));
      setInvalidWorkflows((current) => (current.length === 0 ? current : []));
      workflowRevisions.current.clear();
      setIsLoadingWorkflows((current) => (current ? false : current));
      return;
    }

    setIsLoadingWorkflows(true);
    try {
      const result = await listWorkflows(userId);
      setWorkflows(result.workflows);
      setInvalidWorkflows(result.invalidWorkflows);
      workflowRevisions.current = result.workflowRevisions;
    } finally {
      setIsLoadingWorkflows(false);
    }
  }, [userId]);

  useEffect(() => {
    // biome-ignore lint/nursery/useReactCompiler: starts an asynchronous load on mount, which sets its loading state before awaiting
    void reloadWorkflows();
  }, [reloadWorkflows]);

  const createManagedWorkflow = useCallback(
    async (input: unknown): Promise<WorkflowDefinition> => {
      if (!userId) {
        throw new Error("workflow user_id is not available");
      }

      const result = await createWorkflow(userId, input);
      workflowRevisions.current.set(result.workflow.id, result.updatedAt);
      setWorkflows((current) => [...current, result.workflow]);
      setInvalidWorkflows((current) => current.filter((workflow) => workflow.id !== result.workflow.id));
      return result.workflow;
    },
    [userId],
  );

  const updateManagedWorkflow = useCallback(
    async (workflowId: WorkflowId, input: unknown): Promise<WorkflowDefinition> => {
      if (!userId) {
        throw new Error("workflow user_id is not available");
      }

      const expectedUpdatedAt = workflowRevisions.current.get(workflowId);
      if (!expectedUpdatedAt) throw new Error("workflow revision is not available");
      const result = await updateWorkflow(userId, workflowId, input, expectedUpdatedAt);
      const updated = result.workflow;
      workflowRevisions.current.set(workflowId, result.updatedAt);
      setWorkflows((current) => {
        const hasExisting = current.some((workflow) => workflow.id === workflowId);
        return hasExisting
          ? current.map((workflow) => (workflow.id === workflowId ? updated : workflow))
          : [...current, updated];
      });
      setInvalidWorkflows((current) => current.filter((workflow) => workflow.id !== workflowId));
      return updated;
    },
    [userId],
  );

  const deleteManagedWorkflow = useCallback(
    async (workflowId: WorkflowId): Promise<void> => {
      if (!userId) {
        throw new Error("workflow user_id is not available");
      }

      const expectedUpdatedAt = workflowRevisions.current.get(workflowId);
      if (!expectedUpdatedAt) throw new Error("workflow revision is not available");
      await deleteWorkflow(userId, workflowId, expectedUpdatedAt);
      workflowRevisions.current.delete(workflowId);
      setWorkflows((current) => current.filter((workflow) => workflow.id !== workflowId));
      setInvalidWorkflows((current) => current.filter((workflow) => workflow.id !== workflowId));
    },
    [userId],
  );

  const setManagedWorkflowEnabled = useCallback(
    async (workflowId: WorkflowId, enabled: boolean): Promise<WorkflowDefinition> => {
      if (!userId) {
        throw new Error("workflow user_id is not available");
      }

      const expectedUpdatedAt = workflowRevisions.current.get(workflowId);
      if (!expectedUpdatedAt) throw new Error("workflow revision is not available");
      const result = await setWorkflowEnabled(userId, workflowId, enabled, expectedUpdatedAt);
      const updated = result.workflow;
      workflowRevisions.current.set(workflowId, result.updatedAt);
      setWorkflows((current) => current.map((workflow) => (workflow.id === workflowId ? updated : workflow)));
      return updated;
    },
    [userId],
  );

  const getWorkflowRevision = useCallback(
    (workflowId: WorkflowId) => workflowRevisions.current.get(workflowId) ?? null,
    [],
  );

  return {
    workflows,
    invalidWorkflows,
    userId,
    canManage,
    isLoadingWorkflows,
    reloadWorkflows,
    createManagedWorkflow,
    updateManagedWorkflow,
    deleteManagedWorkflow,
    setManagedWorkflowEnabled,
    getWorkflowRevision,
  };
};
