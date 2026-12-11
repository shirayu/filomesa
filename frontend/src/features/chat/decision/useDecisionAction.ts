import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { DecisionPairSaveResult } from "@/features/chat/hooks/useChatFacade.decisionSave";
import { CHAT_BOUNDARY_KEYS } from "@/features/chat/shared/chatBoundaryKey";
import type { DecisionInputPart, ModelResponse } from "@/types/api/types.gen";
import type { Message, RenderableImagePart } from "@/types/chat";
import type { ChatBoundaryKey, SessionId, WireModelId } from "@/types/semantic-types.gen";
import {
  convertDraftToRequest,
  createEmptyDraft,
  type DecisionDraft,
  type DraftIssue,
  draftFromInputPart,
} from "./decisionDraft";
import {
  createExecutionSnapshot,
  createHeldResult,
  type HeldDecisionResult,
  isDecisionRunAdmitted,
  isStaleRun,
} from "./decisionExecution";
import type { DecisionExecutionSnapshot, DecisionPairMessages } from "./decisionPairSave";
import { runSystemOne } from "./decisionService";

export const DECISION_PHASE = {
  IDLE: "idle",
  INFERRING: "inferring",
  INFERENCE_FAILED: "inference-failed",
  SAVING: "saving",
  SAVE_FAILED: "save-failed",
  SAVE_BLOCKED: "save-blocked",
} as const;
export type DecisionPhase = (typeof DECISION_PHASE)[keyof typeof DECISION_PHASE];

export interface DecisionActionDeps {
  boundaryKey: ChatBoundaryKey;
  isTempMode: boolean;
  currentSessionId: SessionId | undefined;
  activeBranchMessages: Message[];
  decisionModels: ModelResponse[];
  modelCatalogStatus: "loading" | "error" | "empty" | "ready";
  /** Page-selected Decision model; never substituted when it is missing from the catalog. */
  modelId: WireModelId | null;
  /** An explicit model change from the edited input card. */
  onModelChange: (modelId: WireModelId) => void;
  /** Session content is still loading, so the history a run would append to is not known yet. */
  isContentLoading: boolean;
  /** Another chat operation (generation, stop, mutation gate) currently owns the conversation. */
  isChatBusy: boolean;
  mutationUnavailableReason?: string;
  saveDecisionPair: (
    snapshot: DecisionExecutionSnapshot,
    pair: DecisionPairMessages,
    options: { insertLocally: boolean },
  ) => Promise<DecisionPairSaveResult>;
  onError: (error: unknown) => void;
}

export interface DecisionAction {
  isTempMode: boolean;
  openReuse: (message: Message) => void;
  clearInputs: () => void;
  reuseImageCount: number;
  draft: DecisionDraft;
  setDraft: (next: DecisionDraft) => void;
  decisionModels: ModelResponse[];
  modelCatalogStatus: DecisionActionDeps["modelCatalogStatus"];
  phase: DecisionPhase;
  issues: DraftIssue[];
  isBusy: boolean;
  unavailableReason: string | undefined;
  /** The selected model is not a Decision model of the current catalog. */
  isModelUnavailable: boolean;
  isContentLoading: boolean;
  /** True while a held inference result is waiting for a confirmed save. */
  hasUnsavedResult: boolean;
  run: (imageParts: RenderableImagePart[], onAdmitted: () => void) => Promise<void>;
  retrySave: () => Promise<void>;
  /** Gives up the held result (never saved) so a new run can start; the draft stays editable. */
  discardResult: () => void;
}

const isActivePhase = (phase: DecisionPhase) => phase === DECISION_PHASE.INFERRING || phase === DECISION_PHASE.SAVING;
export const useDecisionAction = ({
  boundaryKey,
  isTempMode,
  currentSessionId,
  activeBranchMessages,
  decisionModels,
  modelCatalogStatus,
  modelId,
  onModelChange,
  isContentLoading,
  isChatBusy,
  mutationUnavailableReason,
  saveDecisionPair,
  onError,
}: DecisionActionDeps): DecisionAction => {
  const [draft, setDraft] = useState<DecisionDraft>(() => createEmptyDraft());
  const [phase, setPhase] = useState<DecisionPhase>(DECISION_PHASE.IDLE);
  const [issues, setIssues] = useState<DraftIssue[]>([]);
  const [hasUnsavedResult, setHasUnsavedResult] = useState(false);
  const [reuseImages, setReuseImages] = useState<RenderableImagePart[]>([]);
  const phaseRef = useRef(phase);
  phaseRef.current = phase;
  const heldRef = useRef<HeldDecisionResult | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const boundaryRef = useRef(boundaryKey);
  boundaryRef.current = boundaryKey;
  const latestRef = useRef({
    activeBranchMessages,
    isTempMode,
    currentSessionId,
    saveDecisionPair,
    onError,
    isChatBusy,
    mutationUnavailableReason,
    isContentLoading,
  });
  latestRef.current = {
    activeBranchMessages,
    isTempMode,
    currentSessionId,
    saveDecisionPair,
    onError,
    isChatBusy,
    mutationUnavailableReason,
    isContentLoading,
  };

  // Navigation never retargets an operation: leaving the initiating session or temporary chat drops the
  // in-flight request and any unsaved result instead of saving it somewhere else.
  // biome-ignore lint/correctness/useExhaustiveDependencies: boundaryKey is the intentional reset trigger
  useEffect(() => {
    // The first save of an unsaved new chat creates the session, which moves the boundary key to it. That is
    // this operation's own save completing, not navigation, so the save continuation must still finish it.
    const held = heldRef.current;
    if (
      held &&
      phaseRef.current === DECISION_PHASE.SAVING &&
      held.snapshot.sessionId === undefined &&
      !held.snapshot.isTempMode &&
      held.snapshot.boundaryKey === CHAT_BOUNDARY_KEYS.new
    ) {
      return;
    }
    abortRef.current?.abort();
    abortRef.current = null;
    heldRef.current = null;
    setHasUnsavedResult(false);
    setPhase(DECISION_PHASE.IDLE);
    setIssues([]);
    setDraft(createEmptyDraft());
    setReuseImages([]);
  }, [boundaryKey]);

  useEffect(() => () => abortRef.current?.abort(), []);

  const effectiveDraft = useMemo<DecisionDraft>(() => ({ ...draft, modelId }), [draft, modelId]);
  const selectedModel = decisionModels.find((candidate) => candidate.id === modelId);
  const isModelUnavailable = modelId !== null && selectedModel === undefined;

  const unavailableReason = mutationUnavailableReason;
  const isBusy = isActivePhase(phase) || isChatBusy;

  const finishSave = useCallback((result: DecisionPairSaveResult, onAdmitted?: () => void) => {
    if (result.status === "saved") {
      heldRef.current = null;
      setHasUnsavedResult(false);
      setPhase(DECISION_PHASE.IDLE);
      onAdmitted?.();
      return;
    }
    if (result.status === "blocked") {
      setPhase(DECISION_PHASE.SAVE_BLOCKED);
      return;
    }
    setPhase(DECISION_PHASE.SAVE_FAILED);
    latestRef.current.onError(result.error);
  }, []);

  const save = useCallback(
    async (held: HeldDecisionResult, onAdmitted?: () => void) => {
      setPhase(DECISION_PHASE.SAVING);
      const insertLocally = !held.inserted;
      held.inserted = true;
      const result = await latestRef.current.saveDecisionPair(held.snapshot, held.pair, { insertLocally });
      if (heldRef.current !== held) return;
      finishSave(result, onAdmitted);
    },
    [finishSave],
  );

  const run = useCallback(
    async (imageParts: RenderableImagePart[], onAdmitted: () => void) => {
      const latest = latestRef.current;
      const admitted = isDecisionRunAdmitted({
        isBusy: latest.isChatBusy,
        hasHeldResult: heldRef.current !== null,
        isActive: isActivePhase(phaseRef.current),
        mutationUnavailableReason: latest.mutationUnavailableReason,
        isContentLoading: latest.isContentLoading,
        modelId,
        selectedModel,
        imageCount: imageParts.length,
      });
      if (!admitted) return;
      const conversion = convertDraftToRequest(effectiveDraft);
      if (!conversion.ok) {
        setIssues(conversion.issues);
        return;
      }
      setIssues([]);
      const { activeBranchMessages: branch, isTempMode: temp, currentSessionId: sessionId } = latestRef.current;
      const snapshot = createExecutionSnapshot({
        boundaryKey: boundaryRef.current,
        sessionId,
        isTempMode: temp,
        branch,
      });
      const controller = new AbortController();
      abortRef.current = controller;
      setPhase(DECISION_PHASE.INFERRING);
      try {
        const response = await runSystemOne(
          {
            model: conversion.model,
            state: conversion.state,
            questions: conversion.questions,
            images: imageParts.map((part) => part.media_asset_id),
          },
          controller.signal,
        );
        if (isStaleRun(controller, snapshot, boundaryRef.current)) return;
        const held = createHeldResult({ snapshot, conversion, response, imageParts });
        heldRef.current = held;
        setHasUnsavedResult(true);
        await save(held, onAdmitted);
      } catch (error) {
        if (isStaleRun(controller, snapshot, boundaryRef.current)) return;
        setPhase(DECISION_PHASE.INFERENCE_FAILED);
        latestRef.current.onError(error);
      }
    },
    [effectiveDraft, modelId, selectedModel, save],
  );

  const retrySave = useCallback(async () => {
    const held = heldRef.current;
    if (!held || phaseRef.current === DECISION_PHASE.SAVING) return;
    await save(held);
  }, [save]);

  const discardResult = useCallback(() => {
    heldRef.current = null;
    setHasUnsavedResult(false);
    setPhase(DECISION_PHASE.IDLE);
  }, []);

  const openReuse = useCallback(
    (message: Message) => {
      if (heldRef.current || isActivePhase(phaseRef.current)) return;
      const input = message.parts.find((part): part is DecisionInputPart => part.type === "decision_input");
      if (!input) return;
      setDraft(draftFromInputPart(input));
      setReuseImages(message.parts.filter((part): part is RenderableImagePart => part.type === "image"));
      onModelChange(input.model);
      setIssues([]);
      setPhase(DECISION_PHASE.IDLE);
    },
    [onModelChange],
  );

  const clearInputs = useCallback(() => {
    setDraft(createEmptyDraft(modelId));
    setReuseImages([]);
    setIssues([]);
  }, [modelId]);

  return {
    isTempMode,
    openReuse,
    clearInputs,
    reuseImageCount: reuseImages.length,
    draft: effectiveDraft,
    setDraft,
    decisionModels,
    modelCatalogStatus,
    phase,
    issues,
    isBusy,
    unavailableReason,
    isModelUnavailable,
    isContentLoading,
    hasUnsavedResult,
    run: (imageParts, onAdmitted) => run([...reuseImages, ...imageParts], onAdmitted),
    retrySave,
    discardResult,
  };
};
