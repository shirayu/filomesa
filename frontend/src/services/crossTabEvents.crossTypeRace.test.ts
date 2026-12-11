import { afterEach, describe, expect, it } from "vitest";
import { parseSessionId, trustedCrossTabEventId, trustedCrossTabSourceId } from "@/types/semantic-types.gen";
import type { CrossTabEvent, CrossTabEventEnvelope } from "./crossTabEvents";
import { createCrossTabEventService } from "./crossTabEvents";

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
        channel.onmessage?.(new MessageEvent("message", { data }));
      }
    }
  }

  close(): void {
    MockBroadcastChannel.channels.get(this.name)?.delete(this);
  }
}

const createRandomIdFactory = (...ids: string[]) => {
  let index = 0;
  return () => ids[index++] ?? `extra-${index}`;
};

const dispatchMessage = (channel: MockBroadcastChannel, data: unknown): void => {
  channel.onmessage?.(new MessageEvent("message", { data }));
};

const envelopeFor = (
  overrides: Partial<{ crossTabEventId: CrossTabEventEnvelope["crossTabEventId"]; createdAt: number }>,
  event: CrossTabEvent = { type: "settings.changed", payload: {} },
): CrossTabEventEnvelope => ({
  crossTabEventId: trustedCrossTabEventId("manual-event"),
  sourceTabId: trustedCrossTabSourceId("tab-a"),
  createdAt: 1_000_000,
  ...overrides,
  ...event,
});

afterEach(() => {
  MockBroadcastChannel.channels.clear();
});

describe("cross-tab event type intersection", () => {
  it("keeps type-specific delivery, freshness boundaries, and duplicate identity independent of type", () => {
    let currentTime = 1_000;
    const channels: MockBroadcastChannel[] = [];
    const channelFactory = (name: string) => {
      const channel = new MockBroadcastChannel(name);
      channels.push(channel);
      return channel;
    };
    const serviceA = createCrossTabEventService({
      broadcastChannelFactory: channelFactory,
      randomId: createRandomIdFactory("tab-a", "event-logout", "event-settings", "event-session"),
      navigationType: () => "navigate",
      now: () => currentTime,
    });
    const serviceB = createCrossTabEventService({
      broadcastChannelFactory: channelFactory,
      randomId: createRandomIdFactory("tab-b"),
      navigationType: () => "navigate",
      now: () => currentTime,
    });
    const receivedTypes: string[] = [];

    serviceB.subscribe("auth.logout", (event) => {
      receivedTypes.push(event.type);
    });
    serviceB.subscribe("settings.changed", (event) => {
      receivedTypes.push(event.type);
    });
    serviceB.subscribe("chat.session.changed", (event) => {
      receivedTypes.push(event.type);
    });

    serviceA.publish({ type: "auth.logout", payload: {} });
    serviceA.publish({ type: "settings.changed", payload: {} });
    serviceA.publish({
      type: "chat.session.changed",
      payload: {
        sessionId: parseSessionId("00000000-0000-4000-8000-000000000103"),
        mutation: "saved",
      },
    });
    expect(receivedTypes).toEqual(["auth.logout", "settings.changed", "chat.session.changed"]);

    currentTime = 1_000_000;
    const receiverChannel = channels[1];
    if (!receiverChannel) throw new Error("Expected a receiver BroadcastChannel");
    dispatchMessage(
      receiverChannel,
      envelopeFor(
        { crossTabEventId: trustedCrossTabEventId("cross-type-duplicate"), createdAt: 1_000_000 },
        { type: "auth.logout", payload: {} },
      ),
    );
    dispatchMessage(
      receiverChannel,
      envelopeFor(
        { crossTabEventId: trustedCrossTabEventId("cross-type-duplicate"), createdAt: 1_000_000 },
        { type: "settings.changed", payload: {} },
      ),
    );
    dispatchMessage(
      receiverChannel,
      envelopeFor({ crossTabEventId: trustedCrossTabEventId("stale-event"), createdAt: 699_999 }),
    );
    dispatchMessage(
      receiverChannel,
      envelopeFor({ crossTabEventId: trustedCrossTabEventId("past-boundary"), createdAt: 700_000 }),
    );
    dispatchMessage(
      receiverChannel,
      envelopeFor(
        { crossTabEventId: trustedCrossTabEventId("future-boundary"), createdAt: 1_060_000 },
        {
          type: "chat.session.changed",
          payload: {
            sessionId: parseSessionId("00000000-0000-4000-8000-000000000103"),
            mutation: "saved",
          },
        },
      ),
    );
    dispatchMessage(
      receiverChannel,
      envelopeFor({ crossTabEventId: trustedCrossTabEventId("future-after"), createdAt: 1_060_001 }),
    );

    expect(receivedTypes).toEqual([
      "auth.logout",
      "settings.changed",
      "chat.session.changed",
      "auth.logout",
      "settings.changed",
      "chat.session.changed",
    ]);

    serviceA.close();
    serviceB.close();
  });
});
