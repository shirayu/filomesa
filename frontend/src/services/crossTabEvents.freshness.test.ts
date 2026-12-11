import { afterEach, describe, expect, it, vi } from "vitest";
import { SERVICE_STORAGE_KEYS } from "@/constants/cache";
import { createMessageEvent, requireEventListener } from "@/test/utils/typed-test-fixtures";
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
        channel.onmessage?.(createMessageEvent(data));
      }
    }
  }

  close(): void {
    MockBroadcastChannel.channels.get(this.name)?.delete(this);
  }
}

const getOnlyMockBroadcastChannel = (): MockBroadcastChannel => {
  const channels = MockBroadcastChannel.channels.values().next().value;
  const channel = channels?.values().next().value;
  if (!(channel instanceof MockBroadcastChannel)) {
    throw new Error("Expected one mock BroadcastChannel");
  }
  return channel;
};

const createRandomIdFactory = (...ids: string[]) => {
  let index = 0;
  return () => ids[index++] ?? `extra-${index}`;
};

afterEach(() => {
  MockBroadcastChannel.channels.clear();
  vi.restoreAllMocks();
});

describe("createCrossTabEventService freshness", () => {
  it("applies inclusive freshness boundaries before feature handlers run", () => {
    const service = createCrossTabEventService({
      broadcastChannelFactory: (name) => new MockBroadcastChannel(name),
      randomId: createRandomIdFactory("tab-a"),
      navigationType: () => "navigate",
      now: () => 1_000_000,
    });
    const handler = vi.fn();
    service.subscribe("auth.logout", handler);
    const channel = getOnlyMockBroadcastChannel();
    const envelopeFor = (crossTabEventId: string, createdAt: number) => ({
      crossTabEventId,
      sourceTabId: "tab-b",
      type: "auth.logout",
      createdAt,
      payload: {},
    });

    channel.onmessage?.(createMessageEvent(envelopeFor("event-past-before", 699_999)));
    channel.onmessage?.(createMessageEvent(envelopeFor("event-past-boundary", 700_000)));
    channel.onmessage?.(createMessageEvent(envelopeFor("event-past-after", 700_001)));
    channel.onmessage?.(createMessageEvent(envelopeFor("event-future-boundary", 1_060_000)));
    channel.onmessage?.(createMessageEvent(envelopeFor("event-future-after", 1_060_001)));

    expect(handler).toHaveBeenCalledTimes(3);
    expect(handler).toHaveBeenNthCalledWith(1, expect.objectContaining({ crossTabEventId: "event-past-boundary" }));
    expect(handler).toHaveBeenNthCalledWith(2, expect.objectContaining({ crossTabEventId: "event-past-after" }));
    expect(handler).toHaveBeenNthCalledWith(3, expect.objectContaining({ crossTabEventId: "event-future-boundary" }));
    service.close();
  });

  it("does not remember stale or far-future event ids before accepting a fresh envelope with the same id", () => {
    const service = createCrossTabEventService({
      broadcastChannelFactory: (name) => new MockBroadcastChannel(name),
      randomId: createRandomIdFactory("tab-a"),
      navigationType: () => "navigate",
      now: () => 1_000_000,
    });
    const handler = vi.fn();
    service.subscribe("settings.changed", handler);
    const channel = getOnlyMockBroadcastChannel();
    const envelope = {
      crossTabEventId: "event-reused",
      sourceTabId: "tab-b",
      type: "settings.changed",
      createdAt: 699_999,
      payload: {},
    };

    channel.onmessage?.(createMessageEvent(envelope));
    channel.onmessage?.(createMessageEvent({ ...envelope, createdAt: 1_060_001 }));
    channel.onmessage?.(createMessageEvent({ ...envelope, createdAt: 1_000_000 }));

    expect(handler).toHaveBeenCalledTimes(1);
    expect(handler).toHaveBeenCalledWith(expect.objectContaining({ crossTabEventId: "event-reused" }));
    service.close();
  });

  it("rejects stale replay after duplicate-cache rollover and continues dispatching fresh events", () => {
    let currentTime = 1_000;
    const service = createCrossTabEventService({
      broadcastChannelFactory: (name) => new MockBroadcastChannel(name),
      randomId: createRandomIdFactory("tab-a"),
      navigationType: () => "navigate",
      now: () => currentTime,
    });
    const handler = vi.fn();
    service.subscribe("settings.changed", handler);
    const channel = getOnlyMockBroadcastChannel();
    const envelopeFor = (crossTabEventId: string, createdAt: number) => ({
      crossTabEventId,
      sourceTabId: "tab-b",
      type: "settings.changed",
      createdAt,
      payload: {},
    });

    channel.onmessage?.(createMessageEvent(envelopeFor("event-0", 1_000)));
    for (let index = 1; index <= 256; index += 1) {
      channel.onmessage?.(createMessageEvent(envelopeFor(`event-${index}`, 1_000)));
    }
    currentTime = 302_000;
    channel.onmessage?.(createMessageEvent(envelopeFor("event-0", 1_000)));
    channel.onmessage?.(createMessageEvent(envelopeFor("event-fresh", 302_000)));

    expect(handler).toHaveBeenCalledTimes(258);
    expect(handler).toHaveBeenLastCalledWith(expect.objectContaining({ crossTabEventId: "event-fresh" }));
    service.close();
  });

  it("uses the same freshness validation for storage fallback dispatch", () => {
    let storageListener = (_event: Event): void => undefined;
    const service = createCrossTabEventService({
      broadcastChannelFactory: null,
      windowRef: {
        addEventListener: vi.fn((_type: string, listener: EventListenerOrEventListenerObject) => {
          storageListener = requireEventListener(listener);
        }),
        removeEventListener: vi.fn(),
      },
      randomId: createRandomIdFactory("tab-a"),
      navigationType: () => "navigate",
      now: () => 1_000_000,
    });
    const handler = vi.fn();
    service.subscribe("auth.login", handler);
    const storageEventFor = (crossTabEventId: string, createdAt: number) =>
      new StorageEvent("storage", {
        key: SERVICE_STORAGE_KEYS.CROSS_TAB_EVENT_SENTINEL,
        newValue: JSON.stringify({
          crossTabEventId,
          sourceTabId: "tab-b",
          type: "auth.login",
          createdAt,
          payload: {},
        }),
      });

    storageListener(storageEventFor("event-stale", 699_999));
    storageListener(storageEventFor("event-fresh", 1_000_000));

    expect(handler).toHaveBeenCalledTimes(1);
    expect(handler).toHaveBeenCalledWith(expect.objectContaining({ crossTabEventId: "event-fresh" }));
    service.close();
  });
});
