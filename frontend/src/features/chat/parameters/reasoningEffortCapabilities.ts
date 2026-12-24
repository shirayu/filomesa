import {
  DEFAULT_SELECTABLE_REASONING_EFFORTS,
  REASONING_EFFORT_VALUES,
  type ReasoningEffort,
} from "@/types/api/contracts.gen";

export const getSelectableReasoningEfforts = (
  declaredEfforts: ReasoningEffort[] | null | undefined,
): ReasoningEffort[] =>
  declaredEfforts == null
    ? [...DEFAULT_SELECTABLE_REASONING_EFFORTS]
    : REASONING_EFFORT_VALUES.filter((effort) => declaredEfforts.includes(effort));

export const isReasoningEffortSupported = (
  effort: ReasoningEffort | null | undefined,
  declaredEfforts: ReasoningEffort[] | null | undefined,
): boolean => effort == null || declaredEfforts == null || declaredEfforts.includes(effort);
