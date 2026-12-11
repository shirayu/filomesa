import { act, renderHook } from "@testing-library/react";
import { flushSync } from "react-dom";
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
import { DECISION_PHASE, type DecisionActionDeps, useDecisionAction } from "./useDecisionAction";

const runSystemOne = vi.hoisted(() => vi.fn());
vi.mock("./decisionService", () => ({ runSystemOne }));

const model = trustedWireModelId("llama/decider");
const sessionA = buildSessionId("session-a");
const sessionB = buildSessionId("session-b");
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

const readyDraft = () => ({
  ...createEmptyDraft(model),
  stateText: "The ticket is open.",
  questions: [createDraftQuestion("noul", "Is it urgent?")],
});

const mount = (deps: DecisionActionDeps) => {
  const hook = renderHook((props: DecisionActionDeps) => useDecisionAction(props), { initialProps: deps });
  act(() => hook.result.current.setDraft(readyDraft()));
  return hook;
};

describe("useDecisionAction", () => {
  beforeEach(() => {
    runSystemOne.mockReset();
    runSystemOne.mockResolvedValue(response);
  });

  it("runs System One once, then saves the pair parented on the captured branch tip", async () => {
    const deps = baseDeps();
    const onAdmitted = vi.fn();
    const { result } = mount(deps);

    await act(() => result.current.run([], onAdmitted));

    expect(runSystemOne).toHaveBeenCalledTimes(1);
    expect(runSystemOne.mock.calls[0]?.[0]).toEqual({
      model,
      state: "The ticket is open.",
      questions: { q1: { type: "noul", instructions: "Is it urgent?" } },
      images: [],
    });
    expect(deps.saveDecisionPair).toHaveBeenCalledTimes(1);
    const [snapshot, pair, options] = firstCall(vi.mocked(deps.saveDecisionPair));
    expect(options).toEqual({ insertLocally: true });
    expect(snapshot.sessionId).toBe(sessionA);
    expect(pair.user.parent_chat_message_id).toBe(parent);
    expect(pair.assistant.parent_chat_message_id).toBe(pair.user.id);
    expect(pair.user.parts[0]).toMatchObject({ type: "decision_input", model });
    expect(pair.assistant.parts[0]).toMatchObject({ type: "decision_output", answers: response.answers });
    expect(result.current.phase).toBe(DECISION_PHASE.IDLE);
    expect(result.current.draft.stateText).toBe("The ticket is open.");
    expect(result.current.draft.questions[0]?.instructions).toBe("Is it urgent?");
    expect(onAdmitted).toHaveBeenCalledTimes(1);
  });

  it("clears editable inputs while preserving the selected model", () => {
    const { result } = mount(baseDeps());

    act(() => result.current.clearInputs());

    expect(result.current.draft.modelId).toBe(model);
    expect(result.current.draft.stateText).toBe("");
    expect(result.current.draft.questions).toHaveLength(1);
    expect(result.current.draft.questions[0]?.instructions).toBe("");
  });

  it("retries a failed save with the identical pair and never calls System One again", async () => {
    const saveDecisionPair = vi
      .fn()
      .mockResolvedValueOnce({ status: "failed", error: new Error("network") })
      .mockResolvedValueOnce({ status: "saved" });
    const deps = baseDeps({ saveDecisionPair });
    const { result } = mount(deps);

    await act(() => result.current.run([], vi.fn()));
    expect(result.current.phase).toBe(DECISION_PHASE.SAVE_FAILED);
    expect(result.current.hasUnsavedResult).toBe(true);
    expect(deps.onError).toHaveBeenCalledTimes(1);

    await act(() => result.current.run([], vi.fn()));
    expect(runSystemOne).toHaveBeenCalledTimes(1);

    await act(() => result.current.retrySave());

    expect(runSystemOne).toHaveBeenCalledTimes(1);
    expect(saveDecisionPair).toHaveBeenCalledTimes(2);
    const [firstSnapshot, firstPair, firstOptions] = saveDecisionPair.mock.calls[0] ?? [];
    const [secondSnapshot, secondPair, secondOptions] = saveDecisionPair.mock.calls[1] ?? [];
    expect(secondSnapshot).toBe(firstSnapshot);
    expect(secondPair).toBe(firstPair);
    expect(firstOptions).toEqual({ insertLocally: true });
    expect(secondOptions).toEqual({ insertLocally: false });
    expect(result.current.phase).toBe(DECISION_PHASE.IDLE);
    expect(result.current.hasUnsavedResult).toBe(false);
    expect(result.current.draft.stateText).toBe("The ticket is open.");
  });

  it("drops a late result when the session changed during inference instead of saving it elsewhere", async () => {
    let resolveInference: (value: SystemOneResponse) => void = () => undefined;
    runSystemOne.mockReturnValue(
      new Promise<SystemOneResponse>((resolve) => {
        resolveInference = resolve;
      }),
    );
    const deps = baseDeps();
    const { result, rerender } = mount(deps);

    let running: Promise<void> = Promise.resolve();
    act(() => {
      running = result.current.run([], vi.fn());
    });
    expect(result.current.phase).toBe(DECISION_PHASE.INFERRING);

    rerender({
      ...deps,
      boundaryKey: createSessionChatBoundaryKey(sessionB),
      currentSessionId: sessionB,
      activeBranchMessages: [],
    });
    await act(async () => {
      resolveInference(response);
      await running;
    });

    expect(deps.saveDecisionPair).not.toHaveBeenCalled();
    expect(result.current.phase).toBe(DECISION_PHASE.IDLE);
    expect(result.current.hasUnsavedResult).toBe(false);
  });

  it("clears the in-memory draft when navigating to another session", () => {
    const deps = baseDeps();
    const { result, rerender } = mount(deps);
    expect(result.current.draft.stateText).toBe("The ticket is open.");

    rerender({
      ...deps,
      boundaryKey: createSessionChatBoundaryKey(sessionB),
      currentSessionId: sessionB,
      activeBranchMessages: [],
    });

    expect(result.current.draft.stateText).toBe("");
    expect(result.current.draft.modelId).toBe(model);
  });

  it("keeps the captured parent when the active branch moves on during inference", async () => {
    let resolveInference: (value: SystemOneResponse) => void = () => undefined;
    runSystemOne.mockReturnValue(
      new Promise<SystemOneResponse>((resolve) => {
        resolveInference = resolve;
      }),
    );
    const deps = baseDeps();
    const { result, rerender } = mount(deps);

    let running: Promise<void> = Promise.resolve();
    act(() => {
      running = result.current.run([], vi.fn());
    });
    const laterTip: Message = { ...branch[0], id: buildMessageId("later-tip") };
    rerender({ ...deps, activeBranchMessages: [...branch, laterTip] });
    await act(async () => {
      resolveInference(response);
      await running;
    });

    const [snapshot, pair] = firstCall(vi.mocked(deps.saveDecisionPair));
    expect(snapshot.parentMessageId).toBe(parent);
    expect(snapshot.branchMessages).toEqual(branch);
    expect(pair.user.parent_chat_message_id).toBe(parent);
  });

  it("keeps the held result when the save is blocked and does not infer again", async () => {
    const saveDecisionPair = vi.fn().mockResolvedValue({ status: "blocked", reason: "mutation-gate" });
    const { result } = mount(baseDeps({ saveDecisionPair }));

    await act(() => result.current.run([], vi.fn()));

    expect(result.current.phase).toBe(DECISION_PHASE.SAVE_BLOCKED);
    expect(result.current.hasUnsavedResult).toBe(true);
    expect(runSystemOne).toHaveBeenCalledTimes(1);
  });

  it("retains a result whose session or parent can no longer be authorized and lets the user discard it", async () => {
    const saveDecisionPair = vi
      .fn<DecisionActionDeps["saveDecisionPair"]>()
      .mockResolvedValue({ status: "blocked", reason: "mutation-gate" });
    const { result } = mount(baseDeps({ saveDecisionPair }));

    await act(() => result.current.run([], vi.fn()));
    await act(() => result.current.retrySave());

    expect(result.current.phase).toBe(DECISION_PHASE.SAVE_BLOCKED);
    expect(result.current.hasUnsavedResult).toBe(true);
    expect(saveDecisionPair).toHaveBeenCalledTimes(2);
    expect(runSystemOne).toHaveBeenCalledTimes(1);

    act(() => result.current.discardResult());
    expect(result.current.hasUnsavedResult).toBe(false);

    await act(() => result.current.run([], vi.fn()));
    expect(runSystemOne).toHaveBeenCalledTimes(2);
    const [firstSnapshot, firstPair] = firstCall(saveDecisionPair);
    const [secondSnapshot, secondPair] = saveDecisionPair.mock.calls[2] ?? [];
    expect(secondSnapshot?.userMessageId).not.toBe(firstSnapshot.userMessageId);
    expect(secondPair?.user.id).not.toBe(firstPair.user.id);
  });

  it("does not start a run while the conversation reports a mutation as unavailable", async () => {
    const { result } = mount(baseDeps({ mutationUnavailableReason: "Canonical update required" }));

    await act(() => result.current.run([], vi.fn()));

    expect(runSystemOne).not.toHaveBeenCalled();
  });

  it("reports an inference failure without holding a result so the user can run again", async () => {
    runSystemOne.mockRejectedValueOnce(new Error("upstream"));
    const deps = baseDeps();
    const { result } = mount(deps);

    await act(() => result.current.run([], vi.fn()));

    expect(result.current.phase).toBe(DECISION_PHASE.INFERENCE_FAILED);
    expect(result.current.hasUnsavedResult).toBe(false);
    expect(deps.saveDecisionPair).not.toHaveBeenCalled();

    await act(() => result.current.run([], vi.fn()));
    expect(runSystemOne).toHaveBeenCalledTimes(2);
    expect(result.current.phase).toBe(DECISION_PHASE.IDLE);
  });

  it("rejects an invalid draft before any request and exposes the issues", async () => {
    const deps = baseDeps();
    const { result } = renderHook(() => useDecisionAction(deps));

    await act(() => result.current.run([], vi.fn()));

    expect(runSystemOne).not.toHaveBeenCalled();
    expect(result.current.issues.length).toBeGreaterThan(0);
  });

  it("does not start while another chat operation is busy", async () => {
    const deps = baseDeps({ isChatBusy: true });
    const { result } = mount(deps);

    await act(() => result.current.run([], vi.fn()));

    expect(runSystemOne).not.toHaveBeenCalled();
  });

  it("uses the temporary-chat boundary without a session id", async () => {
    const saveDecisionPair = vi.fn<DecisionActionDeps["saveDecisionPair"]>().mockResolvedValue({ status: "saved" });
    const { result } = mount(
      baseDeps({
        boundaryKey: CHAT_BOUNDARY_KEYS.temp,
        isTempMode: true,
        currentSessionId: undefined,
        activeBranchMessages: [],
        saveDecisionPair,
      }),
    );

    await act(() => result.current.run([], vi.fn()));

    const [snapshot] = firstCall(saveDecisionPair);
    expect(snapshot).toMatchObject({ isTempMode: true, sessionId: undefined, parentMessageId: null });
  });

  it("completes the first Decision of an unsaved new chat even though the save moves the boundary to the new session", async () => {
    const onAdmitted = vi.fn();
    let hook: ReturnType<typeof mount> | undefined;
    const newChatDeps = baseDeps({
      boundaryKey: CHAT_BOUNDARY_KEYS.new,
      currentSessionId: undefined,
      activeBranchMessages: [],
    });
    const saveDecisionPair = vi.fn<DecisionActionDeps["saveDecisionPair"]>().mockImplementation(async () => {
      // The real save publishes the created session before resolving, which changes the boundary key.
      flushSync(() =>
        hook?.rerender({
          ...newChatDeps,
          boundaryKey: createSessionChatBoundaryKey(sessionA),
          currentSessionId: sessionA,
        }),
      );
      return { status: "saved" };
    });
    hook = mount({ ...newChatDeps, saveDecisionPair });

    await act(() => hook.result.current.run([], onAdmitted));

    expect(saveDecisionPair).toHaveBeenCalledTimes(1);
    expect(onAdmitted).toHaveBeenCalledTimes(1);
    expect(hook.result.current.draft.stateText).toBe("The ticket is open.");
  });

  describe("admission", () => {
    const image: RenderableImagePart = {
      type: "image",
      media_type: "image/png",
      media_asset_id: buildMediaAssetId("asset-1"),
    };

    it.each([
      ["a model missing from the catalog", { decisionModels: [] }],
      ["content that is still loading", { isContentLoading: true }],
      ["a conversation that is busy", { isChatBusy: true }],
    ])("sends no inference or save request for %s and keeps the draft", async (_label, overrides) => {
      const deps = baseDeps(overrides);
      const onAdmitted = vi.fn();
      const { result } = mount(deps);
      const draftBefore = result.current.draft;

      await act(() => result.current.run([], onAdmitted));

      expect(runSystemOne).not.toHaveBeenCalled();
      expect(deps.saveDecisionPair).not.toHaveBeenCalled();
      expect(onAdmitted).not.toHaveBeenCalled();
      expect(result.current.draft).toEqual(draftBefore);
      expect(result.current.phase).toBe(DECISION_PHASE.IDLE);
    });

    it("refuses images for a model without image input and sends them for one with", async () => {
      const withoutImages = baseDeps();
      const first = mount(withoutImages);
      await act(() => first.result.current.run([image], vi.fn()));
      expect(runSystemOne).not.toHaveBeenCalled();
      expect(withoutImages.saveDecisionPair).not.toHaveBeenCalled();

      const withImages = baseDeps({ decisionModels: [imageDecisionModel] });
      const second = mount(withImages);
      await act(() => second.result.current.run([image], vi.fn()));
      expect(runSystemOne).toHaveBeenCalledTimes(1);
      expect(runSystemOne.mock.calls[0]?.[0].images).toEqual([image.media_asset_id]);
    });

    it("uses the page-selected model without substituting another one from the catalog", () => {
      const other = { ...decisionModel, id: trustedWireModelId("llama/other") };
      const { result } = renderHook(() =>
        useDecisionAction(baseDeps({ decisionModels: [other, decisionModel], modelId: null })),
      );

      expect(result.current.draft.modelId).toBeNull();
      expect(result.current.isModelUnavailable).toBe(false);
    });

    it("reports a selected model missing from the catalog as unavailable", () => {
      const { result } = renderHook(() => useDecisionAction(baseDeps({ decisionModels: [] })));

      expect(result.current.isModelUnavailable).toBe(true);
      expect(result.current.draft.modelId).toBe(model);
    });

    it("reports an explicit model change when an input card is edited", () => {
      const onModelChange = vi.fn();
      const { result } = renderHook(() => useDecisionAction(baseDeps({ onModelChange })));

      act(() =>
        result.current.openReuse({
          ...branch[0]!,
          parts: [
            {
              type: "decision_input",
              model: trustedWireModelId("llama/other"),
              state: "s",
              questions: { q1: { type: "noul", instructions: "Is it?" } },
            },
          ],
        }),
      );

      expect(onModelChange).toHaveBeenCalledWith("llama/other");
    });
  });
});
