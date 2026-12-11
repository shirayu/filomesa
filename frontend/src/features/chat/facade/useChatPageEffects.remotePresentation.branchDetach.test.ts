import { renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  getExpectedSessionRevision,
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

// This tab selected the older branch even though a newer sibling leaf already exists. Scroll
// following is independent from branch selection, so the tab can still be at the bottom while
// `selected-assistant` is not the visible tree's latest leaf.
const branchDetachedMessages = [
  buildMessage("root", null, "user", "root"),
  { ...buildMessage("selected-user", "root", "user", "selected question"), created_at: "2026-02-20T00:01:00Z" },
  {
    ...buildMessage("selected-assistant", "selected-user", "assistant", "selected answer"),
    created_at: "2026-02-20T00:01:01Z",
  },
  { ...buildMessage("latest-user", "root", "user", "latest question"), created_at: "2026-02-20T00:02:00Z" },
  {
    ...buildMessage("latest-assistant", "latest-user", "assistant", "latest answer"),
    created_at: "2026-02-20T00:02:01Z",
  },
];

const remoteAfterBranchDetachMessages = [
  ...branchDetachedMessages,
  { ...buildMessage("remote-user", "root", "user", "remote question"), created_at: "2026-02-20T00:03:00Z" },
  {
    ...buildMessage("remote-assistant", "remote-user", "assistant", "remote answer"),
    created_at: "2026-02-20T00:03:01Z",
  },
];

describe("useChatPageEffects - detached branch remote presentation", () => {
  beforeEach(() => {
    setupDomEffectTestEnv();
    resetChatSaveCoordinatorForTest();
  });

  afterEach(() => {
    teardownDomEffectTestEnv();
  });

  it.each([CHAT_SESSION_CHANGED_MUTATION.SAVED, CHAT_SESSION_CHANGED_MUTATION.TITLE_UPDATED])(
    "keeps a user-selected branch pending when %s is the last hint before a graph-different response",
    (recordedMutation) => {
      const pendingRemotePresentation = createMockPendingRemotePresentation();
      const crossTabSessionChangeHintsRef: React.RefObject<Map<typeof sessionId, ChatSessionChangedMutation>> = {
        current: new Map(),
      };
      const params = createParams({
        isLoading: false,
        sessionId,
        currentSessionId: sessionId,
        allMessages: branchDetachedMessages,
        activeMessageId: buildMessageId("selected-assistant"),
        historyData: buildChatHistoryResponse(
          buildSessionResponse(sessionId, { revision: buildSessionRevision(1) }),
          branchDetachedMessages,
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

      crossTabSessionChangeHintsRef.current.set(sessionId, recordedMutation);
      rerender({
        ...params,
        historyData: buildChatHistoryResponse(
          buildSessionResponse(sessionId, { revision: buildSessionRevision(2) }),
          remoteAfterBranchDetachMessages,
        ),
      });
      vi.advanceTimersByTime(20);

      expect(params.loadChatHistory).not.toHaveBeenCalled();
      expect(pendingRemotePresentation.setPendingSnapshot).toHaveBeenCalledWith(
        expect.objectContaining({ sessionId, latestLeafId: buildMessageId("remote-assistant") }),
      );
      expect(getExpectedSessionRevision(sessionId)).toBe(buildSessionRevision(1));
    },
  );
});
