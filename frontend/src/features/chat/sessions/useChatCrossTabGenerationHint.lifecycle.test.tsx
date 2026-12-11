import fs from "node:fs";
import path from "node:path";
import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { GENERATION_HINT_EXPIRY_MS } from "@/features/chat/sessions/chatSessionGenerationEvents";
import { useChatCrossTabGenerationHint } from "@/features/chat/sessions/useChatCrossTabGenerationHint";
import {
  CHAT_SESSION_GENERATION_PHASE,
  type ChatSessionGenerationPhase,
  CROSS_TAB_EVENT_TYPE,
  type CrossTabEventEnvelope,
  type CrossTabEventFor,
  type CrossTabEventType,
} from "@/services/crossTabEvents";
import {
  buildCrossTabEventId,
  buildCrossTabSourceId,
  buildGenerationEpisodeId,
  buildSessionId,
} from "@/test/utils/semantic-type-builders";
import { parseJsonObject } from "@/test/utils/typed-test-fixtures";

type Handler<TType extends CrossTabEventType> = (event: CrossTabEventEnvelope<CrossTabEventFor<TType>>) => void;

const handlers = vi.hoisted(() => new Map<CrossTabEventType, Set<Handler<CrossTabEventType>>>());
const subscribeMock = vi.hoisted(() =>
  vi.fn((type: CrossTabEventType, handler: Handler<CrossTabEventType>) => {
    const bucket = handlers.get(type) ?? new Set<Handler<CrossTabEventType>>();
    bucket.add(handler);
    handlers.set(type, bucket);
    return () => {
      bucket.delete(handler);
    };
  }),
);

vi.mock("@/services/crossTabEventBus", () => ({
  crossTabEventService: {
    subscribe: subscribeMock,
  },
}));

const GENERATION_STATE_EVENT_TYPE = CROSS_TAB_EVENT_TYPE.CHAT_SESSION_GENERATION_STATE;

const provenLifecyclePaths = new Set<string>();
let visibilityState: DocumentVisibilityState;

// Each lifecycle test records its inventory slug here; the closing test compares the proven set
// against the additive contract fixture inventory, so an inventory row without an executed test
// (or a marker without an inventory row) fails the suite.
const markLifecyclePathProven = (slug: string): void => {
  provenLifecyclePaths.add(slug);
};

const publishGenerationState = (
  sessionLabel: string,
  episodeLabel: string,
  phase: ChatSessionGenerationPhase,
): void => {
  for (const handler of handlers.get(GENERATION_STATE_EVENT_TYPE) ?? []) {
    handler({
      crossTabEventId: buildCrossTabEventId(`event-${episodeLabel}-${phase}`),
      sourceTabId: buildCrossTabSourceId("tab-remote"),
      type: GENERATION_STATE_EVENT_TYPE,
      createdAt: 1,
      payload: {
        sessionId: buildSessionId(sessionLabel),
        episodeId: buildGenerationEpisodeId(episodeLabel),
        phase,
      },
    });
  }
};

const publishSessionDeleted = (sessionLabel: string): void => {
  for (const handler of handlers.get(CROSS_TAB_EVENT_TYPE.CHAT_SESSION_DELETED) ?? []) {
    handler({
      crossTabEventId: buildCrossTabEventId(`event-deleted-${sessionLabel}`),
      sourceTabId: buildCrossTabSourceId("tab-remote"),
      type: CROSS_TAB_EVENT_TYPE.CHAT_SESSION_DELETED,
      createdAt: 1,
      payload: { sessionId: buildSessionId(sessionLabel) },
    });
  }
};

const publishSessionChangedSaved = (sessionLabel: string): void => {
  for (const handler of handlers.get(CROSS_TAB_EVENT_TYPE.CHAT_SESSION_CHANGED) ?? []) {
    handler({
      crossTabEventId: buildCrossTabEventId(`event-changed-${sessionLabel}`),
      sourceTabId: buildCrossTabSourceId("tab-remote"),
      type: CROSS_TAB_EVENT_TYPE.CHAT_SESSION_CHANGED,
      createdAt: 1,
      payload: { sessionId: buildSessionId(sessionLabel), mutation: "saved" },
    });
  }
};

const renderGenerationHint = (sessionLabel: string | undefined) =>
  renderHook(({ currentSessionId }) => useChatCrossTabGenerationHint({ currentSessionId }), {
    initialProps: {
      currentSessionId: sessionLabel === undefined ? undefined : buildSessionId(sessionLabel),
    },
  });

const generationStateFixture: { lifecycle_paths: { slug: string }[] } = (() => {
  const parsed = parseJsonObject(
    fs.readFileSync(
      path.resolve(process.cwd(), "tests/fixtures/cross_tab_event/generation-state-contract.json"),
      "utf8",
    ),
  );
  const rows = parsed.lifecycle_paths;
  if (!Array.isArray(rows)) {
    throw new Error("Expected lifecycle_paths rows in the generation-state contract fixture");
  }
  return { lifecycle_paths: rows.map((row) => ({ slug: String(parseJsonObject(JSON.stringify(row)).slug) })) };
})();

describe("useChatCrossTabGenerationHint lifecycle", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    visibilityState = "visible";
    vi.spyOn(document, "visibilityState", "get").mockImplementation(() => visibilityState);
    handlers.clear();
    subscribeMock.mockClear();
  });

  afterEach(() => {
    vi.clearAllTimers();
    vi.useRealTimers();
    vi.restoreAllMocks();
    vi.clearAllMocks();
  });

  it("activates the hint when a started event announces an episode", () => {
    const { result } = renderGenerationHint("session-1");
    expect(result.current.isRemoteGenerationActive).toBe(false);

    act(() => publishGenerationState("session-1", "episode-1", CHAT_SESSION_GENERATION_PHASE.STARTED));

    expect(result.current.isRemoteGenerationActive).toBe(true);
    markLifecyclePathProven("started-creates-episode-hint");
  });

  it("refreshes the expiry only for the episode named by a heartbeat", () => {
    const { result } = renderGenerationHint("session-1");

    act(() => publishGenerationState("session-1", "episode-1", CHAT_SESSION_GENERATION_PHASE.STARTED));
    act(() => vi.advanceTimersByTime(GENERATION_HINT_EXPIRY_MS - 1_000));
    expect(result.current.isRemoteGenerationActive).toBe(true);

    act(() => publishGenerationState("session-1", "episode-1", CHAT_SESSION_GENERATION_PHASE.HEARTBEAT));
    act(() => vi.advanceTimersByTime(GENERATION_HINT_EXPIRY_MS - 1_000));
    expect(result.current.isRemoteGenerationActive).toBe(true);

    act(() => vi.advanceTimersByTime(2_000));
    expect(result.current.isRemoteGenerationActive).toBe(false);
    markLifecyclePathProven("heartbeat-refreshes-matching-episode");
  });

  it("clears the hint when the matching episode ends", () => {
    const { result } = renderGenerationHint("session-1");

    act(() => publishGenerationState("session-1", "episode-1", CHAT_SESSION_GENERATION_PHASE.STARTED));
    expect(result.current.isRemoteGenerationActive).toBe(true);

    act(() => publishGenerationState("session-1", "episode-1", CHAT_SESSION_GENERATION_PHASE.ENDED));
    expect(result.current.isRemoteGenerationActive).toBe(false);
    markLifecyclePathProven("matching-ended-clears-episode");
  });

  it("ignores an ended event for an episode the receiver never tracked", () => {
    const { result } = renderGenerationHint("session-1");

    act(() => publishGenerationState("session-2", "episode-foreign", CHAT_SESSION_GENERATION_PHASE.STARTED));
    expect(result.current.isRemoteGenerationActive).toBe(false);

    act(() => publishGenerationState("session-1", "episode-1", CHAT_SESSION_GENERATION_PHASE.STARTED));
    act(() => publishGenerationState("session-1", "episode-stale", CHAT_SESSION_GENERATION_PHASE.ENDED));

    expect(result.current.isRemoteGenerationActive).toBe(true);
    markLifecyclePathProven("stale-ended-non-effect");
  });

  it("ignores an ended event for a different active episode of the same session", () => {
    const { result } = renderGenerationHint("session-1");

    act(() => publishGenerationState("session-1", "episode-1", CHAT_SESSION_GENERATION_PHASE.STARTED));
    act(() => publishGenerationState("session-1", "episode-2", CHAT_SESSION_GENERATION_PHASE.ENDED));

    expect(result.current.isRemoteGenerationActive).toBe(true);
    markLifecyclePathProven("other-episode-ended-non-effect");
  });

  it("keeps another concurrent episode active when one episode ends", () => {
    const { result } = renderGenerationHint("session-1");

    act(() => publishGenerationState("session-1", "episode-1", CHAT_SESSION_GENERATION_PHASE.STARTED));
    act(() => publishGenerationState("session-1", "episode-2", CHAT_SESSION_GENERATION_PHASE.STARTED));
    act(() => publishGenerationState("session-1", "episode-2", CHAT_SESSION_GENERATION_PHASE.ENDED));

    expect(result.current.isRemoteGenerationActive).toBe(true);

    act(() => publishGenerationState("session-1", "episode-1", CHAT_SESSION_GENERATION_PHASE.ENDED));
    expect(result.current.isRemoteGenerationActive).toBe(false);
    markLifecyclePathProven("concurrent-episode-terminal-keeps-other-active");
  });

  it("refreshes only the named concurrent episode when its heartbeat arrives", () => {
    const { result } = renderGenerationHint("session-1");

    act(() => publishGenerationState("session-1", "episode-1", CHAT_SESSION_GENERATION_PHASE.STARTED));
    act(() => publishGenerationState("session-1", "episode-2", CHAT_SESSION_GENERATION_PHASE.STARTED));
    act(() => publishGenerationState("session-1", "episode-1", CHAT_SESSION_GENERATION_PHASE.HEARTBEAT));
    act(() => publishGenerationState("session-1", "episode-1", CHAT_SESSION_GENERATION_PHASE.ENDED));

    expect(result.current.isRemoteGenerationActive).toBe(true);

    act(() => publishGenerationState("session-1", "episode-2", CHAT_SESSION_GENERATION_PHASE.ENDED));
    expect(result.current.isRemoteGenerationActive).toBe(false);
    markLifecyclePathProven("concurrent-episode-heartbeat-keeps-other-active");
  });

  it("does not clear the hint from chat.session.changed(saved), which only starts canonical recovery", () => {
    const { result } = renderGenerationHint("session-1");

    act(() => publishGenerationState("session-1", "episode-1", CHAT_SESSION_GENERATION_PHASE.STARTED));
    act(() => publishSessionChangedSaved("session-1"));

    expect(result.current.isRemoteGenerationActive).toBe(true);
    const subscribedTypes = subscribeMock.mock.calls.map(([type]) => type);
    expect(subscribedTypes).not.toContain(CROSS_TAB_EVENT_TYPE.CHAT_SESSION_CHANGED);
    markLifecyclePathProven("session-changed-saved-non-effect");
  });

  it("clears every episode recorded for a deleted session and leaves other sessions intact", () => {
    const { result, rerender } = renderGenerationHint("session-1");

    act(() => publishGenerationState("session-1", "episode-1", CHAT_SESSION_GENERATION_PHASE.STARTED));
    act(() => publishGenerationState("session-2", "episode-2", CHAT_SESSION_GENERATION_PHASE.STARTED));
    expect(result.current.isRemoteGenerationActive).toBe(true);

    act(() => publishSessionDeleted("session-1"));
    expect(result.current.isRemoteGenerationActive).toBe(false);

    rerender({ currentSessionId: buildSessionId("session-2") });
    expect(result.current.isRemoteGenerationActive).toBe(true);
    markLifecyclePathProven("session-deleted-clears-all-episodes");
  });

  it("self-clears after the heartbeat deadline passes without a matching heartbeat", () => {
    const { result } = renderGenerationHint("session-1");

    act(() => publishGenerationState("session-1", "episode-1", CHAT_SESSION_GENERATION_PHASE.STARTED));
    expect(result.current.isRemoteGenerationActive).toBe(true);

    act(() => vi.advanceTimersByTime(GENERATION_HINT_EXPIRY_MS));
    expect(result.current.isRemoteGenerationActive).toBe(false);
    markLifecyclePathProven("heartbeat-expiry-clears-episode");
  });

  it("drops hints on focus as a canonical re-check and lets heartbeats repopulate them", () => {
    const { result } = renderGenerationHint("session-1");

    act(() => publishGenerationState("session-1", "episode-1", CHAT_SESSION_GENERATION_PHASE.STARTED));
    expect(result.current.isRemoteGenerationActive).toBe(true);

    act(() => {
      window.dispatchEvent(new Event("focus"));
    });
    expect(result.current.isRemoteGenerationActive).toBe(false);

    act(() => publishGenerationState("session-1", "episode-1", CHAT_SESSION_GENERATION_PHASE.HEARTBEAT));
    expect(result.current.isRemoteGenerationActive).toBe(true);
    markLifecyclePathProven("focus-recovery-clears-hints");
  });

  it("drops hints on an explicit hidden-to-visible transition and lets heartbeats repopulate them", () => {
    const { result } = renderGenerationHint("session-1");

    act(() => publishGenerationState("session-1", "episode-1", CHAT_SESSION_GENERATION_PHASE.STARTED));
    expect(result.current.isRemoteGenerationActive).toBe(true);

    visibilityState = "hidden";
    act(() => {
      document.dispatchEvent(new Event("visibilitychange"));
    });
    visibilityState = "visible";
    act(() => document.dispatchEvent(new Event("visibilitychange")));
    expect(result.current.isRemoteGenerationActive).toBe(false);

    act(() => publishGenerationState("session-1", "episode-1", CHAT_SESSION_GENERATION_PHASE.HEARTBEAT));
    expect(result.current.isRemoteGenerationActive).toBe(true);
  });

  it("clears the hint for the session being left behind on session change", () => {
    const { result, rerender } = renderGenerationHint("session-1");

    act(() => publishGenerationState("session-1", "episode-1", CHAT_SESSION_GENERATION_PHASE.STARTED));
    expect(result.current.isRemoteGenerationActive).toBe(true);

    rerender({ currentSessionId: buildSessionId("session-2") });
    expect(result.current.isRemoteGenerationActive).toBe(false);

    // Returning well before the original expiry deadline: the hint stays cleared instead of being
    // retained from the pre-departure entry, proving the left-behind entry was dropped.
    rerender({ currentSessionId: buildSessionId("session-1") });
    expect(result.current.isRemoteGenerationActive).toBe(false);

    // The still-active episode is re-announced by its next heartbeat.
    act(() => publishGenerationState("session-1", "episode-1", CHAT_SESSION_GENERATION_PHASE.HEARTBEAT));
    expect(result.current.isRemoteGenerationActive).toBe(true);
    markLifecyclePathProven("session-change-clears-left-behind-hint");
  });

  it("clears every tracked episode and timer on unmount", () => {
    const { result, unmount } = renderGenerationHint("session-1");

    act(() => publishGenerationState("session-1", "episode-1", CHAT_SESSION_GENERATION_PHASE.STARTED));
    expect(result.current.isRemoteGenerationActive).toBe(true);
    expect(vi.getTimerCount()).toBeGreaterThan(0);

    unmount();
    expect(vi.getTimerCount()).toBe(0);
    expect(handlers.get(GENERATION_STATE_EVENT_TYPE)?.size ?? 0).toBe(0);
    expect(handlers.get(CROSS_TAB_EVENT_TYPE.CHAT_SESSION_DELETED)?.size ?? 0).toBe(0);
    markLifecyclePathProven("unmount-clears-all-episodes");
  });

  it("proves every lifecycle inventory row from the additive contract fixture exactly once", () => {
    const inventorySlugs = generationStateFixture.lifecycle_paths.map((row) => row.slug);
    expect([...provenLifecyclePaths].sort()).toEqual([...inventorySlugs].sort());
  });
});
