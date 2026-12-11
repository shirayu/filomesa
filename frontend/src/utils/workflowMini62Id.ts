import { decodeMini62IdToUuid, encodeUuidToMini62Id, isMini62Id } from "@/lib/mini62Id";
import { parseWorkflowId, type WorkflowId } from "@/types/semantic-types.gen";

const WORKFLOW_MINI62_ID_PREFIX = "wf";

export const toWorkflowMini62Id = (workflowId: WorkflowId): string => {
  // lint: closed-contract-boundary-exempt - shared mini62 codec is a generic string-keyed encoder used across ID kinds
  return encodeUuidToMini62Id(WORKFLOW_MINI62_ID_PREFIX, workflowId);
};

export const fromWorkflowMini62Id = (externalOrUuid: string): string => {
  return decodeMini62IdToUuid(WORKFLOW_MINI62_ID_PREFIX, externalOrUuid);
};

export const isWorkflowMini62Id = (value: string): boolean => {
  return isMini62Id(WORKFLOW_MINI62_ID_PREFIX, value);
};

export const toWorkflowMini62IdForDisplay = (workflowId: WorkflowId): string => {
  try {
    return toWorkflowMini62Id(workflowId);
  } catch {
    // lint: closed-contract-boundary-exempt - display fallback returns the WorkflowId as plain display text
    return workflowId;
  }
};

const splitCsv = (value: string): string[] => {
  return value
    .split(",")
    .map((item) => item.trim())
    .filter((item) => item.length > 0);
};

export const toWorkflowMini62IdCsv = (value: string): string => {
  return splitCsv(value)
    .map((item) => toWorkflowMini62Id(parseWorkflowId(item)))
    .join(",");
};

export const fromWorkflowMini62IdCsvSafe = (value: string): string => {
  return splitCsv(value)
    .map((item) => {
      try {
        return fromWorkflowMini62Id(item);
      } catch {
        // Keep invalid token as-is so caller can decide to clear it.
        return item;
      }
    })
    .join(",");
};
