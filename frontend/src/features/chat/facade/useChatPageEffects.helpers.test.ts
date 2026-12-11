import { describe, expect, it, vi } from "vitest";
import { buildMessageId, buildPartId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import type { ChatMessageResponse } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import type { OperationError } from "@/types/errors";
import type { MessageId } from "@/types/semantic-types.gen";
import {
  classifySessionIdentityTransition,
  createSessionIdentityState,
  loadHistoryWithPreferredActiveId,
  resetSessionScopedUiState,
  type SessionIdentityState,
  synchronizeCanonicalMessages,
} from "./useChatPageEffects.helpers";

const buildApiMessage = (
  id: string,
  role: ChatMessageResponse["role"],
  parentChatMessageId: string | null,
  content: string,
  createdAt: string,
): ChatMessageResponse => ({
  id: buildMessageId(id),
  role,
  parts: [{ type: "text", text: content }],
  session_id: buildSessionId("session-1"),
  user_id: buildUserId("user-1"),
  parent_chat_message_id: parentChatMessageId ? buildMessageId(parentChatMessageId) : null,
  created_at: createdAt,
});

const buildMessage = (id: string, parentChatMessageId: string | null, content: string, createdAt: string): Message => ({
  ...buildApiMessage(id, "assistant", parentChatMessageId, content, createdAt),
  isStreaming: false,
});

describe("useChatPageEffects.helpers", () => {
  it("prioritizes pending active id and clears preserved ref after consuming pending", () => {
    const messages = [buildApiMessage("leaf", "assistant", null, "answer", "2026-02-20T00:00:00Z")];
    const loadChatHistory = vi.fn();
    const pendingActiveRef: React.RefObject<MessageId | null | undefined> = {
      current: buildMessageId("after-delete-id"),
    };
    const preservedActiveRef: React.RefObject<MessageId | null | undefined> = { current: buildMessageId("stale-id") };

    const result = loadHistoryWithPreferredActiveId(messages, loadChatHistory, pendingActiveRef, preservedActiveRef);

    expect(loadChatHistory).toHaveBeenCalledWith(messages, buildMessageId("after-delete-id"));
    expect(pendingActiveRef.current).toBe(undefined);
    expect(preservedActiveRef.current).toBe(undefined);
    expect(result).toBe("pending-delete");
  });

  it("takes the pending-delete branch over preferLatestLeaf when both are set", () => {
    // A same-tab delete and a cross-tab hint can be pending in the same pass. Deletion intent must
    // still win, and callers must be able to tell that preferLatestLeaf was NOT actually applied.
    const messages = [buildApiMessage("leaf", "assistant", null, "answer", "2026-02-20T00:00:00Z")];
    const loadChatHistory = vi.fn();
    const pendingActiveRef: React.RefObject<MessageId | null | undefined> = {
      current: buildMessageId("after-delete-id"),
    };
    const preservedActiveRef: React.RefObject<MessageId | null | undefined> = { current: undefined };

    const result = loadHistoryWithPreferredActiveId(messages, loadChatHistory, pendingActiveRef, preservedActiveRef, {
      preferLatestLeaf: true,
    });

    expect(loadChatHistory).toHaveBeenCalledWith(messages, buildMessageId("after-delete-id"));
    expect(result).toBe("pending-delete");
  });

  it("preserves the current active leaf for a same-tab refetch by default", () => {
    const messages = [
      buildApiMessage("root", "user", null, "question", "2026-02-20T00:00:00Z"),
      buildApiMessage("leaf", "assistant", "root", "old answer", "2026-02-20T00:00:01Z"),
    ];
    const loadChatHistory = vi.fn();
    const pendingActiveRef: React.RefObject<MessageId | null | undefined> = { current: undefined };
    const preservedActiveRef: React.RefObject<MessageId | null | undefined> = { current: buildMessageId("leaf") };

    const result = loadHistoryWithPreferredActiveId(messages, loadChatHistory, pendingActiveRef, preservedActiveRef);

    expect(loadChatHistory).toHaveBeenCalledWith(messages, buildMessageId("leaf"));
    expect(result).toBe("preserved-active");
  });

  it("falls back to default latest-message selection when nothing is pending or preserved", () => {
    const messages = [buildApiMessage("leaf", "assistant", null, "answer", "2026-02-20T00:00:00Z")];
    const loadChatHistory = vi.fn();
    const pendingActiveRef: React.RefObject<MessageId | null | undefined> = { current: undefined };
    const preservedActiveRef: React.RefObject<MessageId | null | undefined> = { current: undefined };

    const result = loadHistoryWithPreferredActiveId(messages, loadChatHistory, pendingActiveRef, preservedActiveRef);

    expect(loadChatHistory).toHaveBeenCalledWith(messages);
    expect(result).toBe("default-latest");
  });

  it("prefers the latest leaf over the preserved active id for a cross-tab-triggered refetch", () => {
    // Tab B's active leaf ("leaf") is still a childless leaf after tab A's edit-and-submit adds a
    // newer sibling branch ("edited-leaf"), so the default preserve-current-leaf rule would keep
    // showing tab B's stale branch. preferLatestLeaf must skip that rule and let selectActiveLeafId
    // pick the newest leaf by timestamp instead.
    const messages = [
      buildApiMessage("root", "user", null, "question", "2026-02-20T00:00:00Z"),
      buildApiMessage("leaf", "assistant", "root", "old answer", "2026-02-20T00:00:01Z"),
      buildApiMessage("edited-root", "user", null, "edited question", "2026-02-20T00:00:02Z"),
      buildApiMessage("edited-leaf", "assistant", "edited-root", "new answer", "2026-02-20T00:00:03Z"),
    ];
    const loadChatHistory = vi.fn();
    const pendingActiveRef: React.RefObject<MessageId | null | undefined> = { current: undefined };
    const preservedActiveRef: React.RefObject<MessageId | null | undefined> = { current: buildMessageId("leaf") };

    const result = loadHistoryWithPreferredActiveId(messages, loadChatHistory, pendingActiveRef, preservedActiveRef, {
      preferLatestLeaf: true,
    });

    expect(loadChatHistory).toHaveBeenCalledWith(messages, null);
    expect(preservedActiveRef.current).toBe(undefined);
    expect(result).toBe("latest-leaf");
  });

  it("uses same-tab terminal selected leaf instead of replaying a stale preserved active leaf: same-tab-terminal-selection-continuity", () => {
    const messages = [
      buildApiMessage("root", "user", null, "question", "2026-02-20T00:00:00Z"),
      buildApiMessage("old-leaf", "assistant", "root", "old answer", "2026-02-20T00:00:01Z"),
      buildApiMessage("terminal-leaf", "assistant", "root", "new answer", "2026-02-20T00:00:02Z"),
    ];
    const loadChatHistory = vi.fn();
    const pendingActiveRef: React.RefObject<MessageId | null | undefined> = { current: undefined };
    const preservedActiveRef: React.RefObject<MessageId | null | undefined> = {
      current: buildMessageId("old-leaf"),
    };

    const result = loadHistoryWithPreferredActiveId(messages, loadChatHistory, pendingActiveRef, preservedActiveRef, {
      terminalActiveMessageId: buildMessageId("terminal-leaf"),
    });

    expect(loadChatHistory).toHaveBeenCalledWith(messages, buildMessageId("terminal-leaf"));
    expect(preservedActiveRef.current).toBe(undefined);
    expect(result).toBe("terminal-selection");
  });

  describe("classifySessionIdentityTransition", () => {
    it("classifies undefined -> undefined as stable", () => {
      expect(classifySessionIdentityTransition(undefined, undefined)).toBe("stable");
    });

    it("classifies id -> same id as stable", () => {
      const sessionId = buildSessionId("session-a");
      expect(classifySessionIdentityTransition(sessionId, sessionId)).toBe("stable");
    });

    it("classifies undefined -> id as promote", () => {
      expect(classifySessionIdentityTransition(undefined, buildSessionId("session-a"))).toBe("promote");
    });

    it("classifies known id -> different known id as switch", () => {
      expect(classifySessionIdentityTransition(buildSessionId("session-a"), buildSessionId("session-b"))).toBe(
        "switch",
      );
    });

    it("classifies id -> undefined as switch", () => {
      expect(classifySessionIdentityTransition(buildSessionId("session-a"), undefined)).toBe("switch");
    });
  });

  describe("resetSessionScopedUiState", () => {
    const makeRefs = (sessionId: string | undefined, loggedError: OperationError | null = null) => ({
      sessionIdentityStateRef: {
        current: createSessionIdentityState(sessionId ? buildSessionId(sessionId) : undefined),
      } satisfies React.RefObject<SessionIdentityState>,
      clearActivityLogsRef: { current: vi.fn() } satisfies React.RefObject<() => void>,
      clearErrorRef: { current: vi.fn() } satisfies React.RefObject<() => void>,
      clearWorkflowInteractionsRef: { current: vi.fn() } satisfies React.RefObject<() => void>,
      loggedErrorRef: { current: loggedError } satisfies React.RefObject<OperationError | null>,
    });

    it("clears logs, error, and loggedErrorRef when session changes", () => {
      const refs = makeRefs("session-a");
      resetSessionScopedUiState(
        buildSessionId("session-b"),
        refs.sessionIdentityStateRef,
        refs.clearActivityLogsRef,
        refs.clearErrorRef,
        refs.clearWorkflowInteractionsRef,
        refs.loggedErrorRef,
      );

      expect(refs.clearActivityLogsRef.current).toHaveBeenCalledTimes(1);
      expect(refs.clearErrorRef.current).toHaveBeenCalledTimes(1);
      expect(refs.clearWorkflowInteractionsRef.current).toHaveBeenCalledTimes(1);
      expect(refs.loggedErrorRef.current).toBeNull();
      expect(refs.sessionIdentityStateRef.current.previousSessionId).toBe(buildSessionId("session-b"));
      expect(refs.sessionIdentityStateRef.current.promotingSessionId).toBeUndefined();
    });

    it("clears logs and error but preserves workflow interactions on undefined -> id promote, and marks the id as promoting", () => {
      const refs = makeRefs(undefined);
      resetSessionScopedUiState(
        buildSessionId("session-a"),
        refs.sessionIdentityStateRef,
        refs.clearActivityLogsRef,
        refs.clearErrorRef,
        refs.clearWorkflowInteractionsRef,
        refs.loggedErrorRef,
      );

      expect(refs.clearActivityLogsRef.current).toHaveBeenCalledTimes(1);
      expect(refs.clearErrorRef.current).toHaveBeenCalledTimes(1);
      expect(refs.clearWorkflowInteractionsRef.current).not.toHaveBeenCalled();
      expect(refs.loggedErrorRef.current).toBeNull();
      expect(refs.sessionIdentityStateRef.current.previousSessionId).toBe(buildSessionId("session-a"));
      expect(refs.sessionIdentityStateRef.current.promotingSessionId).toBe(buildSessionId("session-a"));
    });

    it("does nothing when session has not changed", () => {
      const refs = makeRefs("session-a");
      resetSessionScopedUiState(
        buildSessionId("session-a"),
        refs.sessionIdentityStateRef,
        refs.clearActivityLogsRef,
        refs.clearErrorRef,
        refs.clearWorkflowInteractionsRef,
        refs.loggedErrorRef,
      );

      expect(refs.clearActivityLogsRef.current).not.toHaveBeenCalled();
      expect(refs.clearErrorRef.current).not.toHaveBeenCalled();
      expect(refs.clearWorkflowInteractionsRef.current).not.toHaveBeenCalled();
    });

    it("clears loggedErrorRef and any stale promotingSessionId when transitioning to undefined session", () => {
      const error: OperationError = { source: "stream", message: "err", retryable: false };
      const refs = makeRefs("session-a", error);
      refs.sessionIdentityStateRef.current.promotingSessionId = buildSessionId("session-a");
      resetSessionScopedUiState(
        undefined,
        refs.sessionIdentityStateRef,
        refs.clearActivityLogsRef,
        refs.clearErrorRef,
        refs.clearWorkflowInteractionsRef,
        refs.loggedErrorRef,
      );

      expect(refs.clearWorkflowInteractionsRef.current).toHaveBeenCalledTimes(1);
      expect(refs.loggedErrorRef.current).toBeNull();
      expect(refs.sessionIdentityStateRef.current.previousSessionId).toBeUndefined();
      expect(refs.sessionIdentityStateRef.current.promotingSessionId).toBeUndefined();
    });
  });

  it("applies the whole canonical saved message when exactly one candidate matches", () => {
    const applyCanonicalMessage = vi.fn();
    const frontendMessage = buildMessage("temp-assistant", "user-1", "answer", "2026-02-20T00:01:00Z");
    const partId = buildPartId("00000000-0000-4000-8000-000000000001");
    const saved = {
      ...buildApiMessage("db-assistant", "assistant", "user-1", "answer", "2026-02-20T00:01:00Z"),
      parts: [{ type: "text" as const, text: "answer", id: partId }],
      generation_telemetry: {
        part_telemetry: {
          [partId]: { source: "answer" },
        },
      },
    };

    synchronizeCanonicalMessages([saved], [frontendMessage], applyCanonicalMessage);

    expect(applyCanonicalMessage).toHaveBeenCalledWith(buildMessageId("temp-assistant"), saved);
  });

  it("does not apply a canonical message when matching candidates are duplicated", () => {
    const applyCanonicalMessage = vi.fn();
    const frontendMessage = buildMessage("temp-assistant", "user-1", "same", "2026-02-20T00:01:00Z");
    const duplicateA = buildApiMessage("db-a", "assistant", "user-1", "same", "2026-02-20T00:01:00Z");
    const duplicateB = buildApiMessage("db-b", "assistant", "user-1", "same", "2026-02-20T00:01:00Z");

    synchronizeCanonicalMessages([duplicateA, duplicateB], [frontendMessage], applyCanonicalMessage);

    expect(applyCanonicalMessage).not.toHaveBeenCalled();
  });
});
