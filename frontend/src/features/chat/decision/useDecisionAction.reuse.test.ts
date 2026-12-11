import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CHAT_BOUNDARY_KEYS, createSessionChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import {
  buildMediaAssetId,
  buildMessageId,
  buildSessionId,
  buildTokenCount,
} from "@/test/utils/semantic-type-builders";
import type { ModelResponse, SystemOneResponse } from "@/types/api/types.gen";
import type { Message, RenderableImagePart } from "@/types/chat";
import { trustedModelAnnotationKey, trustedModelMatchKey, trustedWireModelId } from "@/types/semantic-types.gen";
import { createDraftQuestion, createEmptyDraft } from "./decisionDraft";
import { type DecisionActionDeps, useDecisionAction } from "./useDecisionAction";

const runSystemOne = vi.hoisted(() => vi.fn());
vi.mock("./decisionService", () => ({ runSystemOne }));

const model = trustedWireModelId("llama/decider");
const sessionA = buildSessionId("session-a");
const parent = buildMessageId("parent-message");
const branch: Message[] = [
  {
    id: parent,
    role: "user",
    parts: [{ type: "text", text: "hello" }],
    session_id: sessionA,
    user_id: null,
    parent_chat_message_id: null,
    created_at: "2026-02-20T00:00:00Z",
  },
];
const response: SystemOneResponse = {
  model,
  answers: { q1: { type: "noul", noul: 0.75 } },
  usage: { input_tokens: buildTokenCount(12), output_tokens: buildTokenCount(0) },
};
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
const imageDecisionModel: ModelResponse = {
  ...decisionModel,
  capabilities: { decision_output: "supported", image_input: "supported" },
};
const baseDeps = (overrides: Partial<DecisionActionDeps> = {}): DecisionActionDeps => ({
  boundaryKey: createSessionChatBoundaryKey(sessionA),
  isTempMode: false,
  currentSessionId: sessionA,
  activeBranchMessages: branch,
  decisionModels: [decisionModel],
  modelCatalogStatus: "ready",
  modelId: model,
  onModelChange: vi.fn(),
  isContentLoading: false,
  isChatBusy: false,
  saveDecisionPair: vi.fn().mockResolvedValue({ status: "saved" }),
  onError: vi.fn(),
  ...overrides,
});
const firstCall = <Args extends unknown[]>(mock: { mock: { calls: Args[] } }): Args => {
  const call = mock.mock.calls[0];
  if (!call) throw new Error("expected the mock to have been called");
  return call;
};
const mount = (deps: DecisionActionDeps) => {
  const hook = renderHook((props: DecisionActionDeps) => useDecisionAction(props), { initialProps: deps });
  act(() =>
    hook.result.current.setDraft({
      ...createEmptyDraft(model),
      stateText: "The ticket is open.",
      questions: [createDraftQuestion("noul", "Is it urgent?")],
    }),
  );
  return hook;
};

describe("Decision reuse and runnable tails", () => {
  beforeEach(() => {
    runSystemOne.mockReset();
    runSystemOne.mockResolvedValue(response);
  });
  describe("runnable tails", () => {
    const tailId = buildMessageId("tail-input");
    const tailInput: Message = {
      id: tailId,
      role: "user",
      parts: [{ type: "decision_input", model, state: "old", questions: {} }],
      session_id: sessionA,
      user_id: null,
      parent_chat_message_id: null,
      created_at: "2026-02-20T00:00:00Z",
    };

    it.each([
      ["saved", false],
      ["temporary", true],
    ])("appends a %s pair under an input-only tail without touching it", async (_label, isTempMode) => {
      const history = [tailInput];
      const deps = baseDeps({
        isTempMode,
        currentSessionId: isTempMode ? undefined : sessionA,
        activeBranchMessages: history,
      });
      const { result } = mount(deps);

      await act(() => result.current.run([], vi.fn()));

      expect(runSystemOne).toHaveBeenCalledTimes(1);
      const [snapshot, pair] = firstCall(vi.mocked(deps.saveDecisionPair));
      expect(snapshot.parentMessageId).toBe(tailId);
      expect(snapshot.branchMessages).toEqual([tailInput]);
      expect(pair.user.parent_chat_message_id).toBe(tailId);
      expect(pair.assistant.parent_chat_message_id).toBe(pair.user.id);
      expect(history).toEqual([tailInput]);
    });

    it.each([
      ["saved deleted-result tail", false],
      ["saved input-only import tail", false],
      ["temporary deleted-result tail", true],
      ["temporary input-only import tail", true],
    ])("edits an older input and appends under the captured %s", async (_label, isTempMode) => {
      const olderId = buildMessageId("older-decision-input");
      const tailId = buildMessageId("imported-input-only-tail");
      const olderInput: Message = {
        id: olderId,
        role: "user",
        parts: [
          {
            type: "decision_input",
            model,
            state: "Older state",
            questions: { q1: { type: "noul", instructions: "Older question?" } },
          },
        ],
        session_id: sessionA,
        user_id: null,
        parent_chat_message_id: null,
        created_at: "2026-02-20T00:00:00Z",
      };
      const tailInput: Message = {
        ...olderInput,
        id: tailId,
        parts: [
          {
            type: "decision_input",
            model,
            state: "Tail state",
            questions: { q1: { type: "noul", instructions: "Tail question?" } },
          },
        ],
        parent_chat_message_id: olderId,
      };
      const history = [olderInput, tailInput];
      const historyBefore = structuredClone(history);
      const saveDecisionPair = vi.fn<DecisionActionDeps["saveDecisionPair"]>().mockResolvedValue({ status: "saved" });
      const deps = baseDeps({
        isTempMode,
        currentSessionId: isTempMode ? undefined : sessionA,
        activeBranchMessages: history,
        boundaryKey: isTempMode ? CHAT_BOUNDARY_KEYS.temp : createSessionChatBoundaryKey(sessionA),
        saveDecisionPair,
      });
      const { result } = mount(deps);

      act(() => result.current.openReuse(olderInput));
      expect(result.current.draft.stateText).toBe("Older state");
      expect(runSystemOne).not.toHaveBeenCalled();
      expect(saveDecisionPair).not.toHaveBeenCalled();
      expect(history).toEqual(historyBefore);

      await act(() => result.current.run([], vi.fn()));

      expect(runSystemOne).toHaveBeenCalledTimes(1);
      expect(runSystemOne.mock.calls[0]?.[0]).toEqual({
        model,
        state: "Older state",
        questions: { q1: { type: "noul", instructions: "Older question?" } },
        images: [],
      });
      expect(saveDecisionPair).toHaveBeenCalledTimes(1);
      const [snapshot, pair] = firstCall(vi.mocked(saveDecisionPair));
      expect(snapshot.parentMessageId).toBe(tailId);
      expect(pair.user.parent_chat_message_id).toBe(tailId);
      expect(pair.assistant.parent_chat_message_id).toBe(pair.user.id);
      expect(pair.user.parts[0]).toMatchObject({ state: "Older state", model });
      expect(pair.assistant.parts[0]).toMatchObject({ type: "decision_output", model, answers: response.answers });
      expect(history).toEqual(historyBefore);
    });

    it("surfaces a series rejection through the error path and keeps the draft, selection and attachments untouched", async () => {
      const rejection = new Error("DECISION_SERIES_REJECTED");
      const saveDecisionPair = vi
        .fn()
        .mockResolvedValueOnce({ status: "failed", error: rejection })
        .mockResolvedValue({ status: "saved" });
      const deps = baseDeps({ saveDecisionPair });
      const onAdmitted = vi.fn();
      const { result } = mount(deps);
      const draftBefore = result.current.draft;

      await act(() => result.current.run([], onAdmitted));

      expect(deps.onError).toHaveBeenCalledWith(rejection);
      expect(onAdmitted).not.toHaveBeenCalled();
      expect(deps.onModelChange).not.toHaveBeenCalled();
      expect(result.current.draft).toEqual(draftBefore);
      expect(result.current.draft.modelId).toBe(model);
      // The inference result is held for a confirmed save: the user discards it to run again.
      expect(result.current.hasUnsavedResult).toBe(true);

      act(() => result.current.discardResult());
      await act(() => result.current.run([], onAdmitted));

      expect(runSystemOne).toHaveBeenCalledTimes(2);
      expect(onAdmitted).toHaveBeenCalledTimes(1);
    });
  });

  it("reuses image references when reopening a saved input card", async () => {
    const image: RenderableImagePart = {
      type: "image",
      media_type: "image/png",
      media_asset_id: buildMediaAssetId("reuse-image"),
    };
    const deps = baseDeps({ decisionModels: [imageDecisionModel] });
    const { result } = mount(deps);
    const savedInput: Message = {
      ...branch[0]!,
      parts: [
        {
          type: "decision_input",
          model,
          state: "Saved state",
          questions: { q1: { type: "noul", instructions: "Saved question?", criteria: { true: "yes", false: "no" } } },
        },
        image,
      ],
    };

    act(() => result.current.openReuse(savedInput));
    expect(result.current.reuseImageCount).toBe(1);
    expect(runSystemOne).not.toHaveBeenCalled();

    await act(() => result.current.run([], vi.fn()));

    expect(runSystemOne).toHaveBeenCalledTimes(1);
    expect(runSystemOne.mock.calls[0]?.[0].images).toEqual([image.media_asset_id]);
  });
  it("keeps the draft and reused images when inference rejects them, so nothing is dropped or saved", async () => {
    const image: RenderableImagePart = {
      type: "image",
      media_type: "image/png",
      media_asset_id: buildMediaAssetId("missing-image"),
    };
    const rejection = new Error("MEDIA_NOT_FOUND");
    runSystemOne.mockRejectedValueOnce(rejection);
    const deps = baseDeps({ decisionModels: [imageDecisionModel] });
    const { result } = mount(deps);
    act(() =>
      result.current.openReuse({
        ...branch[0]!,
        parts: [
          {
            type: "decision_input",
            model,
            state: "Saved state",
            questions: { q1: { type: "noul", instructions: "Saved question?" } },
          },
          image,
        ],
      }),
    );

    await act(() => result.current.run([], vi.fn()));

    expect(deps.onError).toHaveBeenCalledWith(rejection);
    expect(deps.saveDecisionPair).not.toHaveBeenCalled();
    expect(result.current.hasUnsavedResult).toBe(false);
    expect(result.current.draft.stateText).toBe("Saved state");
    expect(result.current.reuseImageCount).toBe(1);
  });
});
