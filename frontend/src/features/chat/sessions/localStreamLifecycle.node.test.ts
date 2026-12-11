import { describe, expect, it, vi } from "vitest";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import { createLocalStreamLifecycle, hasLocalStreamActivitySince } from "./localStreamLifecycle";

const sessionId = buildSessionId("session-1");
const otherSessionId = buildSessionId("session-2");

describe("local stream lifecycle", () => {
  it("tracks active episodes and monotonic sequence changes", () => {
    const lifecycle = createLocalStreamLifecycle();

    const initial = lifecycle.snapshot(sessionId);
    const first = lifecycle.begin(sessionId);
    const active = lifecycle.snapshot(sessionId);
    const second = lifecycle.begin(sessionId);
    const twiceActive = lifecycle.snapshot(sessionId);

    expect(initial).toEqual({ sequence: 0, activeEpisodeCount: 0 });
    expect(active).toEqual({ sequence: 1, activeEpisodeCount: 1 });
    expect(twiceActive).toEqual({
      sequence: 2,
      activeEpisodeCount: 2,
    });

    first.end();
    expect(lifecycle.snapshot(sessionId)).toEqual({ sequence: 3, activeEpisodeCount: 1 });
    second.end();
    expect(lifecycle.snapshot(sessionId)).toEqual({ sequence: 4, activeEpisodeCount: 0 });
  });

  it("makes terminal notification idempotent and ignores a late terminal call", () => {
    const lifecycle = createLocalStreamLifecycle();
    const listener = vi.fn();
    const unsubscribe = lifecycle.subscribe(sessionId, listener);
    const episode = lifecycle.begin(sessionId);

    episode.end();
    episode.end();

    expect(listener).toHaveBeenCalledTimes(2);
    expect(listener).toHaveBeenNthCalledWith(2, { sequence: 2, activeEpisodeCount: 0 });
    expect(lifecycle.snapshot(sessionId)).toEqual({ sequence: 2, activeEpisodeCount: 0 });
    unsubscribe();
    episode.end();
    expect(listener).toHaveBeenCalledTimes(2);
  });

  it("keeps sessions isolated and identifies activity after a probe snapshot", () => {
    const lifecycle = createLocalStreamLifecycle();
    const probeSnapshot = lifecycle.snapshot(sessionId);
    const episode = lifecycle.begin(otherSessionId);

    expect(lifecycle.snapshot(sessionId)).toEqual({ sequence: 0, activeEpisodeCount: 0 });
    expect(hasLocalStreamActivitySince(probeSnapshot, lifecycle.snapshot(sessionId))).toBe(false);

    const otherProbeSnapshot = lifecycle.snapshot(otherSessionId);
    episode.end();
    expect(hasLocalStreamActivitySince(otherProbeSnapshot, lifecycle.snapshot(otherSessionId))).toBe(true);
  });
});
