import { afterEach, describe, expect, it, vi } from "vitest";
import { SERVICE_STORAGE_KEYS } from "@/constants/cache";
import { parseStoredCrossTabEnvelope } from "@/services/crossTabEvents.contract";
import { createMessageEvent } from "@/test/utils/typed-test-fixtures";
import { createCrossTabEventService, parseCrossTabEventEnvelope } from "./crossTabEvents";

const VALID_SESSION_ID = "00000000-0000-4000-8000-000000000001";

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

describe("parseCrossTabEventEnvelope", () => {
  it.each([
    ["a non-object envelope", null],
    ["an array envelope", []],
    [
      "an invalid model ID",
      {
        crossTabEventId: "event-model-lease-invalid-id",
        sourceTabId: "tab-a",
        type: "model.leases.changed",
        createdAt: 100,
        payload: { modelId: "__default__" },
      },
    ],
    [
      "an unknown session mutation",
      {
        crossTabEventId: "event-unknown-mutation",
        sourceTabId: "tab-a",
        type: "chat.session.changed",
        createdAt: 100,
        payload: { sessionId: VALID_SESSION_ID, mutation: "renamed" },
      },
    ],
    [
      "an empty event ID",
      {
        crossTabEventId: "",
        sourceTabId: "tab-a",
        type: "auth.logout",
        createdAt: 100,
        payload: {},
      },
    ],
    [
      "an empty source ID",
      {
        crossTabEventId: "event-empty-source",
        sourceTabId: "",
        type: "auth.logout",
        createdAt: 100,
        payload: {},
      },
    ],
  ] as const)("rejects %s before an event can be used", (_description, envelope) => {
    expect(parseCrossTabEventEnvelope(envelope)).toBeNull();
  });

  it("accepts known event envelopes with validated raw session IDs and runtime-hint metadata", () => {
    expect(
      parseCrossTabEventEnvelope({
        crossTabEventId: "event-1",
        sourceTabId: "tab-a",
        type: "chat.session.changed",
        createdAt: 100,
        payload: { sessionId: VALID_SESSION_ID, mutation: "saved" },
      }),
    ).toMatchObject({ type: "chat.session.changed" });
  });

  it("rejects invalid session IDs from every session event variant", () => {
    expect(
      parseCrossTabEventEnvelope({
        crossTabEventId: "event-1",
        sourceTabId: "tab-a",
        type: "chat.session.changed",
        createdAt: 100,
        payload: { sessionId: "not-a-uuid", mutation: "saved" },
      }),
    ).toBeNull();
    expect(
      parseCrossTabEventEnvelope({
        crossTabEventId: "event-2",
        sourceTabId: "tab-a",
        type: "chat.session.deleted",
        createdAt: 100,
        payload: { sessionId: "not-a-uuid" },
      }),
    ).toBeNull();
  });

  it("rejects unknown event names and invalid payloads before subscriber dispatch", () => {
    expect(
      parseCrossTabEventEnvelope({
        crossTabEventId: "event-1",
        sourceTabId: "tab-a",
        type: "unknown.event",
        createdAt: 100,
        payload: {},
      }),
    ).toBeNull();
    expect(
      parseCrossTabEventEnvelope({
        crossTabEventId: "event-1",
        sourceTabId: "tab-a",
        type: "auth.logout",
        createdAt: 100,
        payload: { unexpected: true },
      }),
    ).toBeNull();
  });

  it("accepts only the model lease identity hint for model lease changes", () => {
    expect(
      parseCrossTabEventEnvelope({
        crossTabEventId: "event-model-lease",
        sourceTabId: "tab-a",
        type: "model.leases.changed",
        createdAt: 100,
        payload: { modelId: "provider/model" },
      }),
    ).toMatchObject({ payload: { modelId: "provider/model" } });
    expect(
      parseCrossTabEventEnvelope({
        crossTabEventId: "event-model-lease-invalid",
        sourceTabId: "tab-a",
        type: "model.leases.changed",
        createdAt: 100,
        payload: { modelId: "provider/model", leases: [] },
      }),
    ).toBeNull();
  });

  it("rejects cross-tab payloads that try to carry source-of-truth state", () => {
    expect(
      parseCrossTabEventEnvelope({
        crossTabEventId: "event-1",
        sourceTabId: "tab-a",
        type: "chat.session.changed",
        createdAt: 100,
        payload: { sessionId: "session-1", mutation: "saved", revision: 7 },
      }),
    ).toBeNull();
    expect(
      parseCrossTabEventEnvelope({
        crossTabEventId: "event-2",
        sourceTabId: "tab-a",
        type: "chat.session.deleted",
        createdAt: 100,
        payload: { sessionId: "session-1", title: "stale title" },
      }),
    ).toBeNull();
  });

  it("rejects null and malformed stored envelopes", () => {
    expect(parseStoredCrossTabEnvelope(null)).toBeNull();
    expect(parseStoredCrossTabEnvelope("{not-json")).toBeNull();
  });

  it("accepts generation-state envelopes carrying episode identity and a closed phase", () => {
    expect(
      parseCrossTabEventEnvelope({
        crossTabEventId: "event-1",
        sourceTabId: "tab-a",
        type: "chat.session.generation-state",
        createdAt: 100,
        payload: { sessionId: VALID_SESSION_ID, episodeId: "episode-1", phase: "started" },
      }),
    ).toMatchObject({
      type: "chat.session.generation-state",
      payload: { sessionId: VALID_SESSION_ID, episodeId: "episode-1", phase: "started" },
    });
  });

  it("rejects generation-state envelopes with unknown phases or missing episode identity", () => {
    expect(
      parseCrossTabEventEnvelope({
        crossTabEventId: "event-1",
        sourceTabId: "tab-a",
        type: "chat.session.generation-state",
        createdAt: 100,
        payload: { sessionId: VALID_SESSION_ID, episodeId: "episode-1", phase: "paused" },
      }),
    ).toBeNull();
    expect(
      parseCrossTabEventEnvelope({
        crossTabEventId: "event-2",
        sourceTabId: "tab-a",
        type: "chat.session.generation-state",
        createdAt: 100,
        payload: { sessionId: VALID_SESSION_ID, phase: "heartbeat" },
      }),
    ).toBeNull();
    expect(
      parseCrossTabEventEnvelope({
        crossTabEventId: "event-3",
        sourceTabId: "tab-a",
        type: "chat.session.generation-state",
        createdAt: 100,
        payload: { sessionId: "not-a-uuid", episodeId: "episode-1", phase: "ended" },
      }),
    ).toBeNull();
  });

  it("rejects generation-state payloads that try to carry canonical state", () => {
    expect(
      parseCrossTabEventEnvelope({
        crossTabEventId: "event-1",
        sourceTabId: "tab-a",
        type: "chat.session.generation-state",
        createdAt: 100,
        payload: { sessionId: VALID_SESSION_ID, episodeId: "episode-1", phase: "started", revision: 7 },
      }),
    ).toBeNull();
    expect(
      parseCrossTabEventEnvelope({
        crossTabEventId: "event-2",
        sourceTabId: "tab-a",
        type: "chat.session.generation-state",
        createdAt: 100,
        payload: { sessionId: VALID_SESSION_ID, episodeId: "episode-1", phase: "ended", saved: true },
      }),
    ).toBeNull();
  });
});

describe("createCrossTabEventService", () => {
  it("publishes runtime hints through BroadcastChannel without same-tab dispatch", () => {
    const serviceA = createCrossTabEventService({
      broadcastChannelFactory: (name) => new MockBroadcastChannel(name),
      randomId: createRandomIdFactory("tab-a", "event-1"),
      navigationType: () => "navigate",
      now: () => 100,
    });
    const serviceB = createCrossTabEventService({
      broadcastChannelFactory: (name) => new MockBroadcastChannel(name),
      randomId: createRandomIdFactory("tab-b"),
      navigationType: () => "navigate",
      now: () => 100,
    });
    const handler = vi.fn();
    const sameTabHandler = vi.fn();

    serviceA.subscribe("auth.logout", sameTabHandler);
    serviceB.subscribe("auth.logout", handler);
    serviceA.publish({ type: "auth.logout", payload: {} });

    expect(sameTabHandler).not.toHaveBeenCalled();
    expect(handler).toHaveBeenCalledTimes(1);
    expect(handler).toHaveBeenCalledWith(
      expect.objectContaining({
        crossTabEventId: "event-1",
        sourceTabId: "tab-a",
        type: "auth.logout",
        createdAt: 100,
        payload: {},
      }),
    );

    serviceA.close();
    serviceB.close();
  });

  it("isolates synchronous and asynchronous handler failures from later handlers", async () => {
    const service = createCrossTabEventService({
      broadcastChannelFactory: (name) => new MockBroadcastChannel(name),
      randomId: createRandomIdFactory("tab-a"),
      navigationType: () => "navigate",
      now: () => 100,
    });
    const syncFailure = new Error("sync handler failed");
    const asyncFailure = new Error("async handler failed");
    const handlerOrder: string[] = [];
    const reportError = vi.spyOn(console, "error").mockImplementation(() => undefined);
    service.subscribe("auth.logout", () => {
      handlerOrder.push("sync");
      throw syncFailure;
    });
    service.subscribe("auth.logout", async () => {
      handlerOrder.push("async");
      throw asyncFailure;
    });
    service.subscribe("auth.logout", () => {
      handlerOrder.push("normal");
    });
    const channel = getOnlyMockBroadcastChannel();

    expect(() =>
      channel.onmessage?.(
        new MessageEvent("message", {
          data: {
            crossTabEventId: "event-1",
            sourceTabId: "tab-b",
            type: "auth.logout",
            createdAt: 100,
            payload: {},
          },
        }),
      ),
    ).not.toThrow();
    expect(handlerOrder).toEqual(["sync", "async", "normal"]);
    await vi.waitFor(() => expect(reportError).toHaveBeenCalledTimes(2));
    expect(reportError).toHaveBeenNthCalledWith(1, "Cross-tab event handler failed", syncFailure);
    expect(reportError).toHaveBeenNthCalledWith(2, "Cross-tab event handler failed", asyncFailure);

    service.close();
  });

  it("suppresses duplicate event ids and same-tab echoes before feature handlers run", () => {
    const service = createCrossTabEventService({
      broadcastChannelFactory: (name) => new MockBroadcastChannel(name),
      randomId: createRandomIdFactory("tab-a"),
      navigationType: () => "navigate",
      now: () => 100,
    });
    const handler = vi.fn();
    service.subscribe("settings.changed", handler);
    const channel = getOnlyMockBroadcastChannel();
    const envelope = {
      crossTabEventId: "event-1",
      sourceTabId: "tab-b",
      type: "settings.changed",
      createdAt: 100,
      payload: {},
    };

    channel.onmessage?.(createMessageEvent(envelope));
    channel.onmessage?.(createMessageEvent(envelope));
    channel.onmessage?.(createMessageEvent({ ...envelope, crossTabEventId: "event-2", sourceTabId: "tab-a" }));

    expect(handler).toHaveBeenCalledTimes(1);
    service.close();
  });

  it("ignores unknown events and invalid payloads from transports before feature handlers run", () => {
    const service = createCrossTabEventService({
      broadcastChannelFactory: (name) => new MockBroadcastChannel(name),
      randomId: createRandomIdFactory("tab-a"),
      navigationType: () => "navigate",
      now: () => 100,
    });
    const handler = vi.fn();
    service.subscribe("auth.login", handler);
    const channel = getOnlyMockBroadcastChannel();

    channel.onmessage?.(
      createMessageEvent({
        crossTabEventId: "event-1",
        sourceTabId: "tab-b",
        type: "unknown.event",
        createdAt: 100,
        payload: {},
      }),
    );
    channel.onmessage?.(
      createMessageEvent({
        crossTabEventId: "event-2",
        sourceTabId: "tab-b",
        type: "auth.login",
        createdAt: 100,
        payload: { bad: true },
      }),
    );

    expect(handler).not.toHaveBeenCalled();
    service.close();
  });

  it("does not call handlers after unsubscribe or close", () => {
    const service = createCrossTabEventService({
      broadcastChannelFactory: (name) => new MockBroadcastChannel(name),
      randomId: createRandomIdFactory("tab-a"),
      navigationType: () => "navigate",
      now: () => 100,
    });
    const handler = vi.fn();
    const unsubscribe = service.subscribe("auth.logout", handler);
    const channel = getOnlyMockBroadcastChannel();
    const envelope = {
      crossTabEventId: "event-1",
      sourceTabId: "tab-b",
      type: "auth.logout",
      createdAt: 100,
      payload: {},
    };

    unsubscribe();
    channel.onmessage?.(createMessageEvent(envelope));
    service.close();
    channel.onmessage?.(createMessageEvent({ ...envelope, crossTabEventId: "event-2" }));

    expect(handler).not.toHaveBeenCalled();
  });

  it("drops fallback storage events without throwing when localStorage write fails", () => {
    const localStorageRef = {
      setItem: vi.fn(() => {
        throw new Error("local storage unavailable");
      }),
      removeItem: vi.fn(),
    };
    const service = createCrossTabEventService({
      broadcastChannelFactory: null,
      localStorageRef,
      randomId: createRandomIdFactory("tab-a", "event-1"),
      navigationType: () => "navigate",
      now: () => 100,
    });

    expect(() => service.publish({ type: "auth.logout", payload: {} })).not.toThrow();
    expect(localStorageRef.setItem).toHaveBeenCalledWith(
      SERVICE_STORAGE_KEYS.CROSS_TAB_EVENT_SENTINEL,
      expect.stringContaining('"crossTabEventId":"event-1"'),
    );
    expect(localStorageRef.removeItem).not.toHaveBeenCalled();

    service.close();
  });

  it("keeps duplicate suppression bounded so old fresh event ids can be observed again", () => {
    const service = createCrossTabEventService({
      broadcastChannelFactory: (name) => new MockBroadcastChannel(name),
      randomId: createRandomIdFactory("tab-a"),
      navigationType: () => "navigate",
      now: () => 1_000,
    });
    const handler = vi.fn();
    service.subscribe("settings.changed", handler);
    const channel = getOnlyMockBroadcastChannel();
    const envelopeFor = (crossTabEventId: string) => ({
      crossTabEventId,
      sourceTabId: "tab-b",
      type: "settings.changed",
      createdAt: 1_000,
      payload: {},
    });

    channel.onmessage?.(createMessageEvent(envelopeFor("event-0")));
    for (let index = 1; index <= 256; index += 1) {
      channel.onmessage?.(createMessageEvent(envelopeFor(`event-${index}`)));
    }
    channel.onmessage?.(createMessageEvent(envelopeFor("event-0")));

    expect(handler).toHaveBeenCalledTimes(258);
    service.close();
  });
});
