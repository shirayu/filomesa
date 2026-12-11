import type { WorkflowDefinition } from "./types";

export const getEffectiveWorkflowEnabled = (workflowEnabled: boolean, chatOverride?: boolean): boolean =>
  workflowEnabled && (chatOverride ?? true);

export const isWorkflowVisibleForComposer = (workflow: WorkflowDefinition, selectedModel: string | null): boolean => {
  if (!workflow.inputs || Object.keys(workflow.inputs).length === 0) return false;
  if (!getEffectiveWorkflowEnabled(workflow.persistedEnabled ?? workflow.enabled)) return false;
  const aliases = workflow.composer_visibility?.model_id_contains;
  if (!aliases) return true;
  if (!selectedModel) return false;
  const modelId = selectedModel.toLowerCase();
  return aliases.some((alias) => modelId.includes(alias.toLowerCase()));
};
