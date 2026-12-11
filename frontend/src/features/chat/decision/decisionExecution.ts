import { v7 as uuidv7 } from "uuid";
import { CONTENT_PART_TYPE } from "@/types/api/contracts.gen";
import type { DecisionInputPart, DecisionOutputPart, ModelResponse, SystemOneResponse } from "@/types/api/types.gen";
import type { Message, RenderableImagePart } from "@/types/chat";
import { createTemporaryMessageId } from "@/types/chat";
import { type ChatBoundaryKey, parsePartId, type SessionId } from "@/types/semantic-types.gen";
import type { convertDraftToRequest } from "./decisionDraft";
import {
  buildDecisionPairMessages,
  type DecisionExecutionSnapshot,
  type DecisionPairMessages,
} from "./decisionPairSave";
import { serializeDecisionState } from "./decisionSummary";

/** A completed inference whose chat save has not been confirmed; retries reuse it and never call System One again. */
export interface HeldDecisionResult {
  snapshot: DecisionExecutionSnapshot;
  pair: DecisionPairMessages;
  inserted: boolean;
}

export const isStaleRun = (
  controller: AbortController,
  snapshot: DecisionExecutionSnapshot,
  current: ChatBoundaryKey,
) => controller.signal.aborted || snapshot.boundaryKey !== current;

export const createExecutionSnapshot = ({
  boundaryKey,
  sessionId,
  isTempMode,
  branch,
}: {
  boundaryKey: ChatBoundaryKey;
  sessionId: SessionId | undefined;
  isTempMode: boolean;
  branch: Message[];
}): DecisionExecutionSnapshot => {
  const now = new Date().toISOString();
  return {
    boundaryKey,
    sessionId,
    isTempMode,
    branchMessages: branch,
    parentMessageId: branch[branch.length - 1]?.id ?? null,
    userMessageId: createTemporaryMessageId(),
    assistantMessageId: createTemporaryMessageId(),
    createdAt: now,
    assistantCreatedAt: now,
  };
};

export const createHeldResult = ({
  snapshot,
  conversion,
  response,
  imageParts,
}: {
  snapshot: DecisionExecutionSnapshot;
  conversion: Extract<ReturnType<typeof convertDraftToRequest>, { ok: true }>;
  response: SystemOneResponse;
  imageParts: RenderableImagePart[];
}): HeldDecisionResult => {
  const input: DecisionInputPart = {
    id: parsePartId(uuidv7()),
    type: CONTENT_PART_TYPE.DECISION_INPUT,
    model: conversion.model,
    state: serializeDecisionState(conversion.state),
    questions: conversion.storedQuestions,
  };
  const output: DecisionOutputPart = {
    id: parsePartId(uuidv7()),
    type: CONTENT_PART_TYPE.DECISION_OUTPUT,
    model: response.model,
    answers: response.answers,
    usage: response.usage,
  };
  return { snapshot, pair: buildDecisionPairMessages({ snapshot, input, output, imageParts }), inserted: false };
};

/**
 * Admission gates evaluated before any request, so a rejected run leaves draft, selection and attachments
 * untouched. A missing selection is not rejected here: the draft conversion reports it as an issue.
 */
export const isDecisionRunAdmitted = ({
  isBusy,
  hasHeldResult,
  isActive,
  mutationUnavailableReason,
  isContentLoading,
  modelId,
  selectedModel,
  imageCount,
}: {
  isBusy: boolean;
  hasHeldResult: boolean;
  isActive: boolean;
  mutationUnavailableReason: string | undefined;
  isContentLoading: boolean;
  modelId: string | null;
  selectedModel: ModelResponse | undefined;
  imageCount: number;
}): boolean => {
  if (isActive || hasHeldResult || isBusy || mutationUnavailableReason || isContentLoading) return false;
  if (modelId !== null && !selectedModel) return false;
  return !(imageCount > 0 && selectedModel && selectedModel.capabilities?.image_input !== "supported");
};
