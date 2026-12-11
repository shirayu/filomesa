import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useChatFacadeDecisionSave } from "@/features/chat/hooks/useChatFacade.decisionSave";
import { CHAT_BOUNDARY_KEYS, createSessionChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import { buildMediaAssetId, buildSessionId, buildTokenCount } from "@/test/utils/semantic-type-builders";
import type { ModelResponse, SystemOneResponse } from "@/types/api/types.gen";
import type { Message, RenderableImagePart } from "@/types/chat";
import { trustedModelAnnotationKey, trustedModelMatchKey, trustedWireModelId } from "@/types/semantic-types.gen";
import { decisionInputMessage, decisionOutputMessage } from "../test-utils/decisionMessages";
import { createDraftQuestion, createEmptyDraft } from "./decisionDraft";
import { type DecisionActionDeps, useDecisionAction } from "./useDecisionAction";

// Literal expectations for the tails 03-02 leaves runnable: a Run after a deleted result or an imported
// input-only tail appends one new pair under that tail without touching earlier content. The backend
// portable round trip of the same shapes is owned by tests/integration/test_decision_series_portable_round_trip.py.

const runSystemOne = vi.hoisted(() => vi.fn());
vi.mock("./decisionService", () => ({ runSystemOne }));
const saveSession = vi.hoisted(() => vi.fn());
vi.mock("@/features/chat/sessions/chatSessionService", () => ({ chatSessionService: { saveSession } }));

const model = trustedWireModelId("llama/decider");
const sessionId = buildSessionId("session-a");

const decisionModel: ModelResponse = {
  id: model,
  name: "Decider",
  created: 0,
  object: "model",
  owned_by: "test",
  canonical_model_key: trustedModelAnnotationKey("mk1:decider:aaaaaaaa"),
  model_match_key: trustedModelMatchKey("mm1:decider"),
  capabilities: { decision_output: "supported", image_input: "unsupported" },
};

const response: SystemOneResponse = {
  model,
  answers: { q1: { type: "noul", noul: 0.75 } },
  usage: { input_tokens: buildTokenCount(12), output_tokens: buildTokenCount(0) },
};

const image: RenderableImagePart = {
  type: "image",
  media_type: "image/png",
  media_asset_id: buildMediaAssetId("asset-1"),
};

interface HistoryCase {
  label: string;
  /** Active branch in root-to-tail order, the shape the page reads back after reload. */
  branch: () => Message[];
  /** Messages that live on other branches and must stay out of the request. */
  siblings: () => Message[];
  /** Index in `branch` of the message the new input must reference. */
  tailIndex: number;
}

const histories: HistoryCase[] = [
  {
    label: "a tail whose result was deleted",
    branch: () => [decisionInputMessage("input-tail", "llama/decider", null)],
    siblings: () => [
      decisionInputMessage("input-other", "llama/other", null),
      decisionOutputMessage("output-other", "llama/other", "input-other"),
    ],
    tailIndex: 0,
  },
  {
    label: "an imported input-only chain",
    branch: () => [
      decisionInputMessage("input-first", "llama/decider", null),
      decisionInputMessage("input-second", "llama/decider", "input-first"),
    ],
    siblings: () => [],
    tailIndex: 1,
  },
];

const modes = [
  { label: "saved", isTempMode: false },
  { label: "temporary", isTempMode: true },
] as const;

const mountRun = (branch: Message[], isTempMode: boolean, overrides: Partial<DecisionActionDeps> = {}) => {
  const addMessage = vi.fn<(message: Message) => void>();
  const onModelChange = vi.fn();
  const onError = vi.fn();
  const hook = renderHook(() => {
    const saveDecisionPair = useChatFacadeDecisionSave({
      isTempMode,
      currentSessionId: isTempMode ? undefined : sessionId,
      addMessage,
      applyCanonicalMessage: vi.fn(),
    });
    return useDecisionAction({
      boundaryKey: isTempMode ? CHAT_BOUNDARY_KEYS.temp : createSessionChatBoundaryKey(sessionId),
      isTempMode,
      currentSessionId: isTempMode ? undefined : sessionId,
      activeBranchMessages: branch,
      decisionModels: [decisionModel],
      modelCatalogStatus: "ready",
      modelId: model,
      onModelChange,
      isContentLoading: false,
      isChatBusy: false,
      saveDecisionPair,
      onError,
      ...overrides,
    });
  });
  act(() =>
    hook.result.current.setDraft({
      ...createEmptyDraft(model),
      stateText: "The ticket is open.",
      questions: [createDraftQuestion("noul", "Is it urgent?")],
    }),
  );
  return { ...hook, addMessage, onModelChange, onError };
};

describe("Run on a runnable tail", () => {
  beforeEach(() => {
    runSystemOne.mockReset();
    runSystemOne.mockResolvedValue(response);
    saveSession.mockReset();
  });

  describe.each(modes)("$label session", ({ isTempMode }) => {
    it.each(histories)("sends exactly one request and appends one pair under $label", async (history) => {
      const branch = history.branch();
      const siblings = history.siblings();
      const branchBefore = structuredClone(branch);
      const siblingsBefore = structuredClone(siblings);
      saveSession.mockImplementation(async (messages: Message[]) => ({
        session: { id: sessionId, revision: 2 },
        saved_messages: messages.map((message) => ({ ...message, session_id: sessionId })),
      }));
      const { result, addMessage } = mountRun(branch, isTempMode);

      await act(() => result.current.run([], vi.fn()));

      expect(runSystemOne).toHaveBeenCalledTimes(1);
      const added = addMessage.mock.calls.map(([message]) => message);
      expect(added).toHaveLength(2);
      const [newInput, newOutput] = added;
      expect(newInput?.parent_chat_message_id).toBe(branch[history.tailIndex]?.id);
      expect(newOutput?.parent_chat_message_id).toBe(newInput?.id);
      if (isTempMode) {
        expect(saveSession).not.toHaveBeenCalled();
      } else {
        // Batch save resolves a persisted parent only through messages present in the request: the tail is
        // included, and no sibling-branch message is.
        expect(saveSession).toHaveBeenCalledTimes(1);
        expect(saveSession).toHaveBeenCalledWith([...branchBefore, newInput, newOutput], sessionId);
      }
      expect(branch).toEqual(branchBefore);
      expect(siblings).toEqual(siblingsBefore);
    });

    it.each([
      ["an image for a model without image input", {}, [image]],
      ["content that is still loading", { isContentLoading: true }, []],
      ["a mutation the runtime reports as unavailable", { mutationUnavailableReason: "reconnecting" }, []],
    ] as const)("sends no inference or save request for %s", async (_label, overrides, imageParts) => {
      const branch = histories[0]?.branch() ?? [];
      const branchBefore = structuredClone(branch);
      const onAdmitted = vi.fn();
      const { result, addMessage, onModelChange } = mountRun(branch, isTempMode, overrides);
      const draftBefore = result.current.draft;

      await act(() => result.current.run([...imageParts], onAdmitted));

      expect(runSystemOne).not.toHaveBeenCalled();
      expect(saveSession).not.toHaveBeenCalled();
      expect(addMessage).not.toHaveBeenCalled();
      expect(onAdmitted).not.toHaveBeenCalled();
      expect(onModelChange).not.toHaveBeenCalled();
      expect(result.current.draft).toEqual(draftBefore);
      expect(branch).toEqual(branchBefore);
    });
  });

  it("makes no second inference or save request while a failed save still holds its result", async () => {
    const branch = histories[0]?.branch() ?? [];
    saveSession.mockRejectedValue(new Error("save lost"));
    const { result, onError } = mountRun(branch, false);

    await act(() => result.current.run([], vi.fn()));
    expect(onError).toHaveBeenCalledTimes(1);
    expect(result.current.hasUnsavedResult).toBe(true);
    const draftBefore = result.current.draft;

    await act(() => result.current.run([], vi.fn()));

    expect(runSystemOne).toHaveBeenCalledTimes(1);
    expect(saveSession).toHaveBeenCalledTimes(1);
    expect(result.current.draft).toEqual(draftBefore);
  });
});
