import { renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  resetChatSaveCoordinatorForTest,
  seedSessionRevisionForTest,
} from "@/features/chat/sessions/chatSaveCoordinator";
import { buildMessageId, buildSessionId, buildSessionRevision } from "@/test/utils/semantic-type-builders";
import { CHAT_SESSION_CHANGED_MUTATION, type ChatSessionChangedMutation } from "@/types/api/contracts.gen";
import { useChatPageEffects } from "./useChatPageEffects";
import {
  buildChatHistoryResponse,
  buildMessage,
  buildSessionResponse,
  createMockPendingRemotePresentation,
  createParams,
  type EffectParams,
  setupDomEffectTestEnv,
  teardownDomEffectTestEnv,
} from "./useChatPageEffects.testUtils";

const sessionId = buildSessionId("session-1");
const visibleMessages = [
  buildMessage("root", null, "user", "root"),
  buildMessage("child1", "root", "assistant", "old assistant"),
];
const appendedMessages = [
  ...visibleMessages,
  buildMessage("remote-question", "child1", "user", "remote question"),
  buildMessage("assistant-2", "remote-question", "assistant", "remote assistant answer"),
];

describe("useChatPageEffects - descendant append presentation", () => {
  beforeEach(() => {
    setupDomEffectTestEnv();
    resetChatSaveCoordinatorForTest();
  });

  afterEach(() => {
    teardownDomEffectTestEnv();
  });

  it.each([
    ["cross-tab event", true],
    ["missed-event refetch", false],
  ] as const)("auto-applies an identity-preserving append from a %s", (_source, withHint) => {
    const pendingRemotePresentation = createMockPendingRemotePresentation();
    const crossTabSessionChangeHintsRef: React.RefObject<Map<typeof sessionId, ChatSessionChangedMutation>> = {
      current: new Map(),
    };
    const params = createParams({
      isLoading: false,
      sessionId,
      currentSessionId: sessionId,
      allMessages: visibleMessages,
      activeMessageId: buildMessageId("child1"),
      historyData: buildChatHistoryResponse(
        buildSessionResponse(sessionId, { revision: buildSessionRevision(1) }),
        visibleMessages,
      ),
      isFollowingRef: { current: true },
      pendingRemotePresentation,
      crossTabSessionChangeHintsRef,
    });
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });
    seedSessionRevisionForTest(sessionId, 1);
    vi.advanceTimersByTime(20);
    vi.mocked(params.loadChatHistory).mockClear();

    if (withHint) {
      crossTabSessionChangeHintsRef.current.set(sessionId, CHAT_SESSION_CHANGED_MUTATION.SAVED);
    }
    rerender({
      ...params,
      historyData: buildChatHistoryResponse(
        buildSessionResponse(sessionId, { revision: buildSessionRevision(2) }),
        appendedMessages,
      ),
    });
    vi.advanceTimersByTime(20);

    expect(params.loadChatHistory).toHaveBeenCalledOnce();
    expect(vi.mocked(params.loadChatHistory).mock.calls[0]?.[0]).toEqual(appendedMessages);
    expect(vi.mocked(params.loadChatHistory).mock.calls[0]?.[1]).toBe(null);
    expect(pendingRemotePresentation.setPendingSnapshot).not.toHaveBeenCalled();
  });
});
