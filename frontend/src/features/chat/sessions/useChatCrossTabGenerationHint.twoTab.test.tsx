import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  GENERATION_HINT_EXPIRY_MS,
  GENERATION_HINT_HEARTBEAT_INTERVAL_MS,
  type GenerationEpisodeBroadcast,
  startGenerationEpisodeBroadcast,
} from "@/features/chat/sessions/chatSessionGenerationEvents";
import { useChatCrossTabGenerationHint } from "@/features/chat/sessions/useChatCrossTabGenerationHint";
import { CROSS_TAB_EVENT_TYPE, type CrossTabEventService, createCrossTabEventService } from "@/services/crossTabEvents";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import { createMessageEvent } from "@/test/utils/typed-test-fixtures";

// Two-tab transport wiring: the origin tab publishes through its own transport service and the
// receiver tab subscribes through its own transport service, connected by a mock BroadcastChannel
// so envelopes travel the real parse/freshness/dedup path. The bus proxy is bridged to the two
// services because a single test process cannot host two bus registrations.
class MockBroadcastChannel {
  static channels = new Map<string, Set<MockBroadcastChannel>>();

  onmessage: ((event: MessageEvent<unknown>) => void) | null = null;

  constructor(private readonly name: string) {
    const channels = MockBroadcastChannel.channels.get(name) ?? new Set<MockBroadcastChannel>();
    channels.add(this);
    MockBroadcastChannel.channels.set(name, channels);
  }

  postMessage(data: unknown): void {
    for (const channel of MockBroadcastChannel.channels.get(this.name) ?? []) {
      if (channel !== this) {
        channel.onmessage?.(createMessageEvent(data));
      }
    }
  }

  close(): void {
    MockBroadcastChannel.channels.get(this.name)?.delete(this);
  }
}

interface TwoTabTransports {
  origin: CrossTabEventService | null;
  receiver: CrossTabEventService | null;
}

const transports = vi.hoisted(() => {
  const holder: TwoTabTransports = { origin: null, receiver: null };
  return holder;
});

vi.mock("@/services/crossTabEventBus", () => ({
  crossTabEventService: {
    publish: (event: Parameters<CrossTabEventService["publish"]>[0]) => {
      transports.origin?.publish(event);
    },
    subscribe: (
      type: Parameters<CrossTabEventService["subscribe"]>[0],
      handler: Parameters<CrossTabEventService["subscribe"]>[1],
    ) => transports.receiver?.subscribe(type, handler) ?? (() => undefined),
  },
}));

const GENERATION_STATE_EVENT_TYPE = CROSS_TAB_EVENT_TYPE.CHAT_SESSION_GENERATION_STATE;

const createRandomIdFactory = (...ids: string[]) => {
  let index = 0;
  return () => ids[index++] ?? `extra-${index}`;
};

const createTwoTabTransports = () => {
  transports.origin = createCrossTabEventService({
    broadcastChannelFactory: (name) => new MockBroadcastChannel(name),
    randomId: createRandomIdFactory("tab-origin", "event-origin-1", "event-origin-2", "event-origin-3"),
    navigationType: () => "navigate",
  });
  transports.receiver = createCrossTabEventService({
    broadcastChannelFactory: (name) => new MockBroadcastChannel(name),
    randomId: createRandomIdFactory("tab-receiver"),
    navigationType: () => "navigate",
  });
};

describe("cross-tab generation hint across two tabs with a fake clock", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    createTwoTabTransports();
  });

  afterEach(() => {
    transports.origin?.close();
    transports.receiver?.close();
    transports.origin = null;
    transports.receiver = null;
    MockBroadcastChannel.channels.clear();
    vi.clearAllTimers();
    vi.useRealTimers();
    vi.clearAllMocks();
  });

  it("shows the hint while the origin tab generates and leaves no stale hint after the terminal", () => {
    const { result } = renderHook(() =>
      useChatCrossTabGenerationHint({ currentSessionId: buildSessionId("session-shared") }),
    );
    expect(result.current.isRemoteGenerationActive).toBe(false);

    // Episode 1: started travels through the origin transport to the receiver tab.
    let firstBroadcast: GenerationEpisodeBroadcast | null = null;
    act(() => {
      firstBroadcast = startGenerationEpisodeBroadcast(buildSessionId("session-shared"), {
        randomId: () => "episode-two-tab-1",
      });
    });
    expect(result.current.isRemoteGenerationActive).toBe(true);

    // Heartbeats keep the hint alive across several intervals.
    act(() => {
      vi.advanceTimersByTime(GENERATION_HINT_HEARTBEAT_INTERVAL_MS * 3);
    });
    expect(result.current.isRemoteGenerationActive).toBe(true);

    // The matching terminal clears the hint immediately; nothing lingers.
    act(() => {
      firstBroadcast?.stop();
    });
    expect(result.current.isRemoteGenerationActive).toBe(false);
    act(() => {
      vi.advanceTimersByTime(GENERATION_HINT_EXPIRY_MS);
    });
    expect(result.current.isRemoteGenerationActive).toBe(false);

    // Episode 2 proves the cleared state is not sticky: a fresh episode re-announces itself.
    let secondBroadcast: GenerationEpisodeBroadcast | null = null;
    act(() => {
      secondBroadcast = startGenerationEpisodeBroadcast(buildSessionId("session-shared"), {
        randomId: () => "episode-two-tab-2",
      });
    });
    expect(result.current.isRemoteGenerationActive).toBe(true);
    act(() => {
      secondBroadcast?.stop();
    });
    expect(result.current.isRemoteGenerationActive).toBe(false);
  });

  it("keeps a concurrent episode visible when the other origin episode ends", () => {
    const { result } = renderHook(() =>
      useChatCrossTabGenerationHint({ currentSessionId: buildSessionId("session-shared") }),
    );

    let firstBroadcast: GenerationEpisodeBroadcast | null = null;
    let secondBroadcast: GenerationEpisodeBroadcast | null = null;
    act(() => {
      firstBroadcast = startGenerationEpisodeBroadcast(buildSessionId("session-shared"), {
        randomId: () => "episode-concurrent-1",
      });
      secondBroadcast = startGenerationEpisodeBroadcast(buildSessionId("session-shared"), {
        randomId: () => "episode-concurrent-2",
      });
    });
    expect(result.current.isRemoteGenerationActive).toBe(true);

    act(() => {
      secondBroadcast?.stop();
    });
    expect(result.current.isRemoteGenerationActive).toBe(true);

    act(() => {
      firstBroadcast?.stop();
    });
    expect(result.current.isRemoteGenerationActive).toBe(false);
  });

  it("drops the hint when background suspension stops heartbeats and repopulates on re-announcement", () => {
    const { result } = renderHook(() =>
      useChatCrossTabGenerationHint({ currentSessionId: buildSessionId("session-shared") }),
    );

    // The origin tab's heartbeat interval is captured so the test can suspend it without the
    // terminal phase, mirroring an OS-level tab freeze.
    const originIntervalHandles: number[] = [];
    let suspendedBroadcast: GenerationEpisodeBroadcast | null = null;
    act(() => {
      suspendedBroadcast = startGenerationEpisodeBroadcast(buildSessionId("session-shared"), {
        randomId: () => "episode-suspended-1",
        setIntervalFn: (handler, intervalMs) => {
          const handle = window.setInterval(handler, intervalMs);
          originIntervalHandles.push(handle);
          return handle;
        },
      });
    });
    expect(result.current.isRemoteGenerationActive).toBe(true);

    // Background suspension: heartbeats stop without an ended phase.
    const originHeartbeatHandle = originIntervalHandles[0];
    if (originHeartbeatHandle === undefined) {
      throw new Error("Expected the origin tab to schedule a heartbeat interval");
    }
    act(() => {
      window.clearInterval(originHeartbeatHandle);
    });

    // The receiver hint self-clears at the heartbeat deadline.
    act(() => {
      vi.advanceTimersByTime(GENERATION_HINT_EXPIRY_MS);
    });
    expect(result.current.isRemoteGenerationActive).toBe(false);

    // A resumed generation re-announces itself; a focus canonical re-check clears the hint and
    // the next heartbeat repopulates it.
    let resumedBroadcast: GenerationEpisodeBroadcast | null = null;
    act(() => {
      resumedBroadcast = startGenerationEpisodeBroadcast(buildSessionId("session-shared"), {
        randomId: () => "episode-suspended-2",
      });
    });
    expect(result.current.isRemoteGenerationActive).toBe(true);
    act(() => {
      window.dispatchEvent(new Event("focus"));
    });
    expect(result.current.isRemoteGenerationActive).toBe(false);
    act(() => {
      vi.advanceTimersByTime(GENERATION_HINT_HEARTBEAT_INTERVAL_MS);
    });
    expect(result.current.isRemoteGenerationActive).toBe(true);

    act(() => {
      resumedBroadcast?.stop();
    });
    expect(result.current.isRemoteGenerationActive).toBe(false);
    // The suspended broadcast's late terminal is a stale-episode non-effect for the receiver,
    // which tracked the resumed episode; stopping it here keeps timer hygiene.
    act(() => {
      suspendedBroadcast?.stop();
    });
    expect(result.current.isRemoteGenerationActive).toBe(false);
  });

  it("keeps the receiver display-only: receiver lifecycle paths never publish generation-state events", () => {
    const origin = transports.origin;
    if (origin === null) {
      throw new Error("Expected the origin transport to exist");
    }
    const publishSpy = vi.spyOn(origin, "publish");
    const { unmount } = renderHook(() =>
      useChatCrossTabGenerationHint({ currentSessionId: buildSessionId("session-shared") }),
    );

    let broadcast: GenerationEpisodeBroadcast | null = null;
    act(() => {
      broadcast = startGenerationEpisodeBroadcast(buildSessionId("session-shared"), {
        randomId: () => "episode-receiver-quiet",
      });
    });
    act(() => {
      broadcast?.stop();
    });

    const generationPublishes = () =>
      publishSpy.mock.calls.filter((call) => call[0]?.type === GENERATION_STATE_EVENT_TYPE).length;
    // Exactly the producer's started and ended phases reached the origin transport.
    expect(generationPublishes()).toBe(2);

    // Receiver-side clearing (focus re-check, unmount) adds no generation-state publishes.
    act(() => {
      window.dispatchEvent(new Event("focus"));
    });
    unmount();
    expect(generationPublishes()).toBe(2);
  });
});
