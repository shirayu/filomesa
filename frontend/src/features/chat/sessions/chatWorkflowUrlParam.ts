import { parseWorkflowId, type WorkflowId } from "@/types/semantic-types.gen";

export const parseWorkflowParam = (workflowParam: string | undefined): WorkflowId[] => {
  if (!workflowParam) return [];
  return Array.from(
    new Set(
      workflowParam
        .split(",")
        .map((value) => value.trim())
        .filter((value) => value.length > 0),
    ),
  )
    .flatMap((value) => {
      try {
        return [parseWorkflowId(value)];
      } catch {
        return [];
      }
    })
    .sort((a, b) => a.localeCompare(b));
};

export const serializeWorkflowParam = (workflowIds: readonly WorkflowId[]): string | undefined => {
  if (workflowIds.length === 0) return undefined;

  return Array.from(new Set(workflowIds))
    .sort((a, b) => a.localeCompare(b))
    .join(",");
};
