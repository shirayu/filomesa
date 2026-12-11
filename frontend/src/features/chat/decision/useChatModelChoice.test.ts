import { act, renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { CHAT_BOUNDARY_KEYS, createSessionChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import {
  chatTextMessage as chatText,
  decisionInputMessage as input,
  decisionOutputMessage as output,
} from "@/features/chat/test-utils/decisionMessages";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import type { ModelResponse } from "@/types/api/types.gen";
import { trustedModelAnnotationKey, trustedModelMatchKey, trustedWireModelId } from "@/types/semantic-types.gen";
import { COMPOSER_KIND } from "./chatModelChoice";
import { type ChatModelChoiceDeps, useChatModelChoice } from "./useChatModelChoice";

const wire = trustedWireModelId;
const modelOf = (id: string, decision: boolean): ModelResponse => ({
  id: wire(id),
  name: id,
  created: 0,
  object: "model",
  owned_by: "test",
  canonical_model_key: trustedModelAnnotationKey(`mk1:${id.replace("/", "-")}:aaaaaaaa`),
  model_match_key: trustedModelMatchKey(`mm1:${id.replace("/", "-")}`),
  capabilities: decision ? { decision_output: "supported" } : {},
});

const chatModels = [modelOf("chat/one", false), modelOf("chat/two", false)];
const decisionModels = [modelOf("dec/a", true), modelOf("dec/b", true), modelOf("dec/c", true)];

const sessionKey = createSessionChatBoundaryKey(buildSessionId("session-a"));

const baseDeps = (overrides: Partial<ChatModelChoiceDeps> = {}): ChatModelChoiceDeps => ({
  boundaryKey: sessionKey,
  isTempMode: false,
  allMessages: [],
  branchMessages: [],
  contentReady: true,
  chatModels,
  decisionModels,
  selectedChatModel: wire("chat/one"),
  selectChatModel: vi.fn(),
  moveToNewConversation: vi.fn(),
  ...overrides,
});

const mount = (deps: ChatModelChoiceDeps) =>
  renderHook((props: ChatModelChoiceDeps) => useChatModelChoice(props), { initialProps: deps });

// Two sibling branches under one shared Decision pair: A ends in model dec/a, B ends in model dec/b.
const root = input("root", "dec/a", null);
const rootResult = output("root-result", "dec/a", "root");
const branchA = [root, rootResult, input("a-in", "dec/a", "root-result"), output("a-out", "dec/a", "a-in")];
const branchB = [root, rootResult, input("b-in", "dec/b", "root-result")];
const allSiblings = [...branchA, ...branchB.slice(2)];

describe("kind from loaded content", () => {
  it("starts an empty session as chat and lets either kind be selected without confirmation", () => {
    const deps = baseDeps();
    const { result } = mount(deps);
    expect(result.current.kind).toBe(COMPOSER_KIND.CHAT);

    act(() => result.current.select(wire("dec/b")));
    expect(result.current.kind).toBe(COMPOSER_KIND.DECISION);
    expect(result.current.selectedModelId).toBe("dec/b");
    expect(result.current.pendingSwitch).toBeNull();
    expect(deps.selectChatModel).not.toHaveBeenCalled();

    act(() => result.current.select(wire("chat/two")));
    expect(result.current.kind).toBe(COMPOSER_KIND.CHAT);
    expect(deps.selectChatModel).toHaveBeenCalledWith("chat/two");
  });

  it("shows chat and Decision candidates together without changing the chat-only inputs", () => {
    const { result } = mount(baseDeps());

    expect(result.current.catalogModels.map((model) => model.id)).toEqual([
      "chat/one",
      "chat/two",
      "dec/a",
      "dec/b",
      "dec/c",
    ]);
  });

  it("ignores selections while the session content is still loading", () => {
    const deps = baseDeps({ contentReady: false });
    const { result } = mount(deps);

    act(() => result.current.select(wire("dec/a")));

    expect(result.current.pendingSwitch).toBeNull();
    expect(result.current.kind).toBe(COMPOSER_KIND.CHAT);
    expect(deps.selectChatModel).not.toHaveBeenCalled();
  });

  it("keeps the Decision composer for Decision history even when its model left the catalog", () => {
    const { result } = mount(baseDeps({ allMessages: branchB, branchMessages: branchB, decisionModels: [] }));

    expect(result.current.kind).toBe(COMPOSER_KIND.DECISION);
    expect(result.current.decisionModelId).toBe("dec/b");
  });
});

describe("confirmation before changing kind on content", () => {
  it("asks first, changes nothing on cancel, and keeps a same-kind change in the session", () => {
    const history = [chatText("m1", null)];
    const deps = baseDeps({ allMessages: history, branchMessages: history });
    const { result } = mount(deps);

    act(() => result.current.select(wire("dec/a")));
    expect(result.current.pendingSwitch).toEqual({ modelId: "dec/a", targetKind: COMPOSER_KIND.DECISION });
    act(() => result.current.cancelSwitch());
    expect(result.current.pendingSwitch).toBeNull();
    expect(result.current.kind).toBe(COMPOSER_KIND.CHAT);
    expect(result.current.decisionModelId).toBeNull();
    expect(deps.selectChatModel).not.toHaveBeenCalled();
    expect(deps.moveToNewConversation).not.toHaveBeenCalled();

    act(() => result.current.select(wire("chat/two")));
    expect(result.current.pendingSwitch).toBeNull();
    expect(deps.selectChatModel).toHaveBeenCalledWith("chat/two");
    expect(deps.moveToNewConversation).not.toHaveBeenCalled();
  });

  it("moves a saved chat to the new conversation carrying the confirmed Decision model", () => {
    const history = [chatText("m1", null)];
    const deps = baseDeps({ allMessages: history, branchMessages: history });
    const { result, rerender } = mount(deps);

    act(() => result.current.select(wire("dec/c")));
    act(() => result.current.confirmSwitch());
    expect(deps.moveToNewConversation).toHaveBeenCalledTimes(1);
    expect(deps.selectChatModel).not.toHaveBeenCalled();

    rerender({ ...deps, boundaryKey: CHAT_BOUNDARY_KEYS.new, allMessages: [], branchMessages: [] });
    expect(result.current.kind).toBe(COMPOSER_KIND.DECISION);
    expect(result.current.selectedModelId).toBe("dec/c");
  });

  it("resets a temporary chat in place and applies the confirmed chat model", () => {
    const history = [input("i1", "dec/a", null), output("o1", "dec/a", "i1")];
    const deps = baseDeps({
      boundaryKey: CHAT_BOUNDARY_KEYS.temp,
      isTempMode: true,
      allMessages: history,
      branchMessages: history,
    });
    const { result, rerender } = mount(deps);

    act(() => result.current.select(wire("chat/two")));
    expect(result.current.pendingSwitch?.targetKind).toBe(COMPOSER_KIND.CHAT);
    act(() => result.current.confirmSwitch());
    expect(deps.moveToNewConversation).toHaveBeenCalledTimes(1);
    expect(deps.selectChatModel).toHaveBeenCalledWith("chat/two");

    rerender({ ...deps, allMessages: [], branchMessages: [] });
    expect(result.current.kind).toBe(COMPOSER_KIND.CHAT);
  });

  it("does not prompt after every message was deleted and keeps the last kind for the empty session", () => {
    const history = [input("i1", "dec/a", null)];
    const deps = baseDeps({ allMessages: history, branchMessages: history });
    const { result, rerender } = mount(deps);
    expect(result.current.kind).toBe(COMPOSER_KIND.DECISION);

    rerender({ ...deps, allMessages: [], branchMessages: [] });
    expect(result.current.kind).toBe(COMPOSER_KIND.DECISION);

    act(() => result.current.select(wire("chat/two")));
    expect(result.current.pendingSwitch).toBeNull();
    expect(deps.selectChatModel).toHaveBeenCalledWith("chat/two");
    expect(result.current.kind).toBe(COMPOSER_KIND.CHAT);
  });
});

describe("Decision model initialization per active branch", () => {
  it("initializes from the last input of each branch and never writes the default model", () => {
    const deps = baseDeps({ allMessages: allSiblings, branchMessages: branchA });
    const { result, rerender } = mount(deps);
    expect(result.current.decisionModelId).toBe("dec/a");

    rerender({ ...deps, branchMessages: branchB });
    expect(result.current.decisionModelId).toBe("dec/b");

    rerender({ ...deps, branchMessages: branchA });
    expect(result.current.decisionModelId).toBe("dec/a");
    expect(deps.selectChatModel).not.toHaveBeenCalled();
  });

  it("uses an input-only tail and an unavailable branch model without substituting another", () => {
    const deps = baseDeps({
      allMessages: allSiblings,
      branchMessages: branchB,
      decisionModels: decisionModels.slice(0, 1),
    });
    const { result } = mount(deps);

    expect(result.current.decisionModelId).toBe("dec/b");
    expect(result.current.catalogModels.some((model) => model.id === result.current.decisionModelId)).toBe(false);
  });

  it("keeps an explicit same-kind choice across catalog refreshes and appends, then re-initializes on a branch change", () => {
    const deps = baseDeps({ allMessages: allSiblings, branchMessages: branchA });
    const { result, rerender } = mount(deps);

    act(() => result.current.select(wire("dec/c")));
    expect(result.current.decisionModelId).toBe("dec/c");
    expect(result.current.pendingSwitch).toBeNull();

    rerender({ ...deps, decisionModels: [...decisionModels] });
    expect(result.current.decisionModelId).toBe("dec/c");

    const appended = [...branchA, input("a-in-2", "dec/c", "a-out"), output("a-out-2", "dec/c", "a-in-2")];
    rerender({ ...deps, decisionModels: [...decisionModels], allMessages: appended, branchMessages: appended });
    expect(result.current.decisionModelId).toBe("dec/c");

    rerender({ ...deps, allMessages: allSiblings, branchMessages: branchB });
    expect(result.current.decisionModelId).toBe("dec/b");
  });

  it("re-initializes from the remaining input after the result was deleted", () => {
    const deps = baseDeps({ allMessages: branchA, branchMessages: branchA });
    const { result, rerender } = mount(deps);
    act(() => result.current.select(wire("dec/c")));

    const afterDelete = branchA.slice(0, 3);
    rerender({ ...deps, allMessages: afterDelete, branchMessages: afterDelete });

    expect(result.current.decisionModelId).toBe("dec/a");
  });

  it("lets an input-card edit replace the model for the current draft", () => {
    const deps = baseDeps({ allMessages: branchA, branchMessages: branchA });
    const { result } = mount(deps);

    act(() => result.current.setDecisionModelId(wire("dec/b")));

    expect(result.current.selectedModelId).toBe("dec/b");
  });
});
