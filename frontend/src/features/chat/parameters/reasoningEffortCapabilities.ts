import {
  type ReasoningEffort,
  USER_REASONING_EFFORT_VALUES,
  type UserReasoningEffort,
} from "@/types/api/contracts.gen";

export const getSelectableUserReasoningEfforts = (
  declaredEfforts: ReasoningEffort[] | null | undefined,
): UserReasoningEffort[] =>
  declaredEfforts == null
    ? [...USER_REASONING_EFFORT_VALUES]
    : USER_REASONING_EFFORT_VALUES.filter((effort) => declaredEfforts.includes(effort));

export const isReasoningEffortSupported = (
  effort: ReasoningEffort | null | undefined,
  declaredEfforts: ReasoningEffort[] | null | undefined,
): boolean => effort == null || declaredEfforts == null || declaredEfforts.includes(effort);
