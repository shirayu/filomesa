import { QueryClient, QueryObserver } from "@tanstack/react-query";
import { describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import {
  consumePendingReconciliationTrigger,
  removeChatHistoryCache,
  triggerChatHistoryReconciliation,
  triggerVisibleChatHistoryReconciliation,
} from "./chatHistoryReconciliationTrigger";

describe("chat history reconciliation trigger episodes", () => {
  const sessionId = buildSessionId("session-episode");

  const createClient = () => {
    const queryClient = new QueryClient();
    vi.spyOn(queryClient, "refetchQueries").mockResolvedValue(undefined);
    return queryClient;
  };

  it("keeps merged subscribers in FIFO order and settles them once", async () => {
    const queryClient = createClient();
    const calls: string[] = [];

    await triggerChatHistoryReconciliation(queryClient, sessionId, "stop-complete", {
      onPersistedActionOutcome: () => calls.push("first"),
    });
    await triggerChatHistoryReconciliation(queryClient, sessionId, "mutation-completion", {
      onPersistedActionOutcome: () => calls.push("second"),
    });

    const episode = consumePendingReconciliationTrigger(sessionId);
    expect(episode.reason).toBe("mutation-completion");
    episode.onPersistedActionOutcome?.({ status: "noop", notify: false });
    episode.onPersistedActionOutcome?.({ status: "noop", notify: false });

    expect(calls).toEqual(["first", "second"]);
  });

  it("puts callback re-entry into the next episode", async () => {
    const queryClient = createClient();
    const calls: string[] = [];

    await triggerChatHistoryReconciliation(queryClient, sessionId, "stop-complete", {
      onPersistedActionOutcome: () => {
        calls.push("first");
        void triggerChatHistoryReconciliation(queryClient, sessionId, "visible", {
          onPersistedActionOutcome: () => calls.push("next"),
        });
      },
    });

    const episode = consumePendingReconciliationTrigger(sessionId);
    episode.onPersistedActionOutcome?.({ status: "noop", notify: false });
    expect(calls).toEqual(["first"]);

    const nextEpisode = consumePendingReconciliationTrigger(sessionId);
    expect(nextEpisode.reason).toBe("visible");
    nextEpisode.onPersistedActionOutcome?.({ status: "noop", notify: false });
    expect(calls).toEqual(["first", "next"]);
  });

  it("isolates a throwing callback from later subscribers", async () => {
    const queryClient = createClient();
    const report = vi.spyOn(console, "error").mockImplementation(() => undefined);
    const later = vi.fn();

    await triggerChatHistoryReconciliation(queryClient, sessionId, "stop-complete", {
      onPersistedActionOutcome: () => {
        throw new Error("callback failed");
      },
    });
    await triggerChatHistoryReconciliation(queryClient, sessionId, "stop-complete", {
      onPersistedActionOutcome: later,
    });

    const episode = consumePendingReconciliationTrigger(sessionId);
    episode.onPersistedActionOutcome?.({ status: "noop", notify: false });

    expect(later).toHaveBeenCalledWith({ status: "noop", notify: false });
    expect(report).toHaveBeenCalledWith("Chat reconciliation callback failed", expect.any(Error));
  });

  it("settles pending and claimed subscribers as aborted when the session departs", async () => {
    const queryClient = createClient();
    const pending = vi.fn();
    const claimed = vi.fn();

    await triggerChatHistoryReconciliation(queryClient, sessionId, "visible", {
      onPersistedActionOutcome: pending,
    });
    const episode = consumePendingReconciliationTrigger(sessionId);
    episode.onPersistedActionOutcome?.({ status: "noop", notify: false });

    await triggerChatHistoryReconciliation(queryClient, sessionId, "event", {
      onPersistedActionOutcome: claimed,
    });
    removeChatHistoryCache(queryClient, sessionId);

    expect(pending).toHaveBeenCalledWith({ status: "noop", notify: false });
    expect(claimed).toHaveBeenCalledWith({ status: "aborted" });
  });

  it("propagates an active history query failure to the visible trigger caller", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const queryFn = vi.fn().mockRejectedValue(new Error("history fetch failed"));
    const observer = new QueryObserver(queryClient, {
      queryKey: CACHE_KEYS.CHAT_HISTORY(sessionId),
      queryFn,
      retry: false,
    });
    const unsubscribe = observer.subscribe(() => undefined);

    await expect(triggerVisibleChatHistoryReconciliation(queryClient, sessionId)).rejects.toThrow(
      "history fetch failed",
    );

    unsubscribe();
    removeChatHistoryCache(queryClient, sessionId);
  });

  it("keeps the local-stream reason while propagating a failed history query", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const reasons: string[] = [];
    const queryFn = vi.fn().mockImplementation(() => {
      reasons.push(consumePendingReconciliationTrigger(sessionId).reason);
      return Promise.reject(new Error("provider failed"));
    });
    const observer = new QueryObserver(queryClient, {
      queryKey: CACHE_KEYS.CHAT_HISTORY(sessionId),
      queryFn,
      retry: false,
    });
    const unsubscribe = observer.subscribe(() => undefined);
    await vi.waitFor(() => expect(observer.getCurrentResult().status).toBe("error"));
    reasons.length = 0;

    await expect(triggerVisibleChatHistoryReconciliation(queryClient, sessionId, "local-stream")).rejects.toThrow(
      "provider failed",
    );
    expect(reasons).toEqual(["local-stream"]);

    unsubscribe();
    removeChatHistoryCache(queryClient, sessionId);
  });
});
