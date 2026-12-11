import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  GENERATION_HINT_HEARTBEAT_INTERVAL_MS,
  startGenerationEpisodeBroadcast,
} from "@/features/chat/sessions/chatSessionGenerationEvents";
import { CHAT_SESSION_GENERATION_PHASE, CROSS_TAB_EVENT_TYPE } from "@/services/crossTabEvents";
import { buildSessionId } from "@/test/utils/semantic-type-builders";

type PublishedGenerationEvent = { type: string; payload: Record<string, unknown> };

const publishedEvents = vi.hoisted(() => {
  const events: PublishedGenerationEvent[] = [];
  return events;
});
const publishMock = vi.hoisted(() =>
  vi.fn((event: PublishedGenerationEvent) => {
    publishedEvents.push(event);
  }),
);

vi.mock("@/services/crossTabEventBus", () => ({
  crossTabEventService: {
    publish: publishMock,
  },
}));

const GENERATION_STATE_EVENT_TYPE = CROSS_TAB_EVENT_TYPE.CHAT_SESSION_GENERATION_STATE;

describe("startGenerationEpisodeBroadcast", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    publishedEvents.length = 0;
    publishMock.mockClear();
  });

  afterEach(() => {
    vi.clearAllTimers();
    vi.useRealTimers();
    vi.clearAllMocks();
  });

  it("publishes started with one causal episode identity and heartbeats on the interval", () => {
    const broadcast = startGenerationEpisodeBroadcast(buildSessionId("session-1"), {
      randomId: () => "episode-fixture-1",
    });

    expect(publishedEvents).toEqual([
      {
        type: GENERATION_STATE_EVENT_TYPE,
        payload: {
          sessionId: buildSessionId("session-1"),
          episodeId: "episode-fixture-1",
          phase: CHAT_SESSION_GENERATION_PHASE.STARTED,
        },
      },
    ]);

    vi.advanceTimersByTime(GENERATION_HINT_HEARTBEAT_INTERVAL_MS * 2);
    expect(publishedEvents.slice(1)).toEqual([
      {
        type: GENERATION_STATE_EVENT_TYPE,
        payload: {
          sessionId: buildSessionId("session-1"),
          episodeId: "episode-fixture-1",
          phase: CHAT_SESSION_GENERATION_PHASE.HEARTBEAT,
        },
      },
      {
        type: GENERATION_STATE_EVENT_TYPE,
        payload: {
          sessionId: buildSessionId("session-1"),
          episodeId: "episode-fixture-1",
          phase: CHAT_SESSION_GENERATION_PHASE.HEARTBEAT,
        },
      },
    ]);

    broadcast.stop();
  });

  it("publishes ended exactly once with the same episode identity and stops heartbeats", () => {
    const broadcast = startGenerationEpisodeBroadcast(buildSessionId("session-2"), {
      randomId: () => "episode-fixture-2",
    });

    broadcast.stop();
    broadcast.stop();

    vi.advanceTimersByTime(GENERATION_HINT_HEARTBEAT_INTERVAL_MS * 3);

    const terminalEvents = publishedEvents.filter(
      (event) => event.payload.phase === CHAT_SESSION_GENERATION_PHASE.ENDED,
    );
    expect(terminalEvents).toEqual([
      {
        type: GENERATION_STATE_EVENT_TYPE,
        payload: {
          sessionId: buildSessionId("session-2"),
          episodeId: "episode-fixture-2",
          phase: CHAT_SESSION_GENERATION_PHASE.ENDED,
        },
      },
    ]);
    expect(vi.getTimerCount()).toBe(0);
  });

  it("uses distinct episode identities for concurrent episodes", () => {
    const episodeIds = ["episode-3a", "episode-3b"];
    let nextIdIndex = 0;
    const nextEpisodeId = () => {
      const episodeId = episodeIds[nextIdIndex];
      nextIdIndex += 1;
      return episodeId ?? "episode-unknown";
    };
    const first = startGenerationEpisodeBroadcast(buildSessionId("session-3"), { randomId: nextEpisodeId });
    const second = startGenerationEpisodeBroadcast(buildSessionId("session-3"), { randomId: nextEpisodeId });

    expect(first.episodeId).not.toBe(second.episodeId);
    first.stop();
    second.stop();
  });
});
