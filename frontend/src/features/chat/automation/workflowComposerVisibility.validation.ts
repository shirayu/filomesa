import { WORKFLOW_USECASE_ERROR_CODE } from "@/types/workflow/contracts.gen";
import type { WorkflowDefinition } from "./types";
import { WorkflowUseCaseError } from "./usecases.error";

const isRecord = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === "object" && !Array.isArray(value);

const parseAliases = (value: unknown): string[] => {
  if (!Array.isArray(value) || value.length === 0) {
    throw new WorkflowUseCaseError(
      WORKFLOW_USECASE_ERROR_CODE.INVALID,
      "composer model ID aliases must be a non-empty list",
    );
  }
  const aliases: string[] = [];
  for (const alias of value) {
    if (typeof alias !== "string" || !alias.trim()) {
      throw new WorkflowUseCaseError(
        WORKFLOW_USECASE_ERROR_CODE.INVALID,
        "composer model ID aliases must be non-empty strings",
      );
    }
    aliases.push(alias.trim());
  }
  if (new Set(aliases.map((alias) => alias.toLowerCase())).size !== aliases.length) {
    throw new WorkflowUseCaseError(WORKFLOW_USECASE_ERROR_CODE.INVALID, "composer model ID aliases must be unique");
  }
  return aliases;
};

export const parseComposerVisibility = (value: unknown): WorkflowDefinition["composer_visibility"] => {
  if (value === undefined || value === null) return undefined;
  if (!isRecord(value) || Object.keys(value).some((key) => key !== "model_id_contains")) {
    throw new WorkflowUseCaseError(WORKFLOW_USECASE_ERROR_CODE.INVALID, "composer_visibility is invalid");
  }
  return { model_id_contains: parseAliases(value.model_id_contains) };
};
