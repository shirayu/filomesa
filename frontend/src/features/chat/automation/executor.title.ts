import { WORKFLOW_STEP_TYPE } from "@/types/workflow/contracts.gen";
import { createExecutionError } from "./executor.errors";
import type { JsonObject, StepInput, StepOutput } from "./types";

export const executeSetTitleOverrideStep = (params: JsonObject, input: StepInput): StepOutput<null> => {
  const format = params.title_format;
  if (typeof format !== "string" || format.trim().length === 0) {
    throw createExecutionError("step.set.title_override requires non-empty 'title_format'");
  }
  const withoutDateTokens = format.replaceAll("{date}", "");
  if (withoutDateTokens.includes("{") || withoutDateTokens.includes("}")) {
    throw createExecutionError(`step ${WORKFLOW_STEP_TYPE.SET_TITLE_OVERRIDE} supports only the '{date}' token`);
  }
  const timestamp = Date.parse(input.runtime.now);
  if (!Number.isFinite(timestamp)) {
    throw createExecutionError("step.set.title_override runtime.now must be a valid timestamp");
  }
  const date = new Date(timestamp).toISOString().slice(0, 10);
  return {
    patch: { title_override: format.replaceAll("{date}", date) },
    result: null,
    control: "continue",
  };
};
