import { renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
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
const siblingRemoteMessages = [
  ...visibleMessages,
  { ...buildMessage("sibling-user", "root", "user", "edited prompt"), created_at: "2026-02-20T00:01:00Z" },
  {
    ...buildMessage("sibling-assistant", "sibling-user", "assistant", "edited answer"),
    created_at: "2026-02-20T00:01:01Z",
  },
];

describe("useChatPageEffects - remote presentation initial sync", () => {
  beforeEach(() => {
    setupDomEffectTestEnv();
  });

  afterEach(() => {
    teardownDomEffectTestEnv();
  });

  it("keeps a hinted sibling snapshot pending when the initial sync mark has not committed yet", () => {
    const pendingRemotePresentation = createMockPendingRemotePresentation();
    const crossTabSessionChangeHintsRef: React.RefObject<Map<typeof sessionId, ChatSessionChangedMutation>> = {
      current: new Map([[sessionId, CHAT_SESSION_CHANGED_MUTATION.SAVED]]),
    };
    const params = createParams({
      isLoading: false,
      sessionId,
      currentSessionId: sessionId,
      allMessages: visibleMessages,
      activeMessageId: buildMessageId("child1"),
      historyData: {
        ...buildChatHistoryResponse(
          buildSessionResponse(sessionId, { revision: buildSessionRevision(2) }),
          siblingRemoteMessages,
        ),
        runtime_reconciliation_reason: "mutation-completion",
        runtime_history: {
          ...buildChatHistoryResponse(
            buildSessionResponse(sessionId, { revision: buildSessionRevision(2) }),
            siblingRemoteMessages,
          ).runtime_history,
          selection: { kind: "selected-leaf" as const, message_id: buildMessageId("sibling-assistant") },
        },
      },
      isFollowingRef: { current: true },
      pendingRemotePresentation,
      crossTabSessionChangeHintsRef,
      lastSyncedSessionKeyRef: { current: null },
    });

    renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), { initialProps: params });
    vi.advanceTimersByTime(20);

    expect(params.loadChatHistory).not.toHaveBeenCalled();
    expect(pendingRemotePresentation.setPendingSnapshot).toHaveBeenCalledWith(
      expect.objectContaining({ sessionId, latestLeafId: buildMessageId("sibling-assistant") }),
    );
  });
});
