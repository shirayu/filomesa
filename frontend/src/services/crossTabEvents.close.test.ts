import { afterEach, describe, expect, it, vi } from "vitest";
import { createCrossTabEventService } from "./crossTabEvents";

class MockBroadcastChannel {
  onmessage: ((event: MessageEvent<unknown>) => void) | null = null;

  constructor(readonly name: string) {}

  postMessage(_data: unknown): void {}

  close(): void {}
}

const createRandomIdFactory = (...ids: string[]) => {
  let index = 0;
  return () => ids[index++] ?? `extra-${index}`;
};

afterEach(() => {
  vi.restoreAllMocks();
});

describe("createCrossTabEventService close", () => {
  it("makes publish a no-op after close", () => {
    let broadcastChannel: MockBroadcastChannel | undefined;
    const service = createCrossTabEventService({
      broadcastChannelFactory: (name) => {
        broadcastChannel = new MockBroadcastChannel(name);
        vi.spyOn(broadcastChannel, "postMessage");
        return broadcastChannel;
      },
      randomId: createRandomIdFactory("tab-a", "event-1"),
      navigationType: () => "navigate",
    });

    service.close();

    expect(() => service.publish({ type: "auth.logout", payload: {} })).not.toThrow();
    expect(broadcastChannel?.postMessage).not.toHaveBeenCalled();
  });

  it("runs broadcast channel cleanup only once when close is repeated", () => {
    let broadcastChannel: MockBroadcastChannel | undefined;
    const service = createCrossTabEventService({
      broadcastChannelFactory: (name) => {
        broadcastChannel = new MockBroadcastChannel(name);
        vi.spyOn(broadcastChannel, "close");
        return broadcastChannel;
      },
      randomId: createRandomIdFactory("tab-a"),
      navigationType: () => "navigate",
    });

    service.close();
    service.close();

    expect(broadcastChannel?.close).toHaveBeenCalledTimes(1);
  });

  it("runs storage listener cleanup only once when close is repeated", () => {
    const removeEventListener = vi.fn();
    const service = createCrossTabEventService({
      broadcastChannelFactory: null,
      windowRef: {
        addEventListener: vi.fn(),
        removeEventListener,
      },
      randomId: createRandomIdFactory("tab-a"),
      navigationType: () => "navigate",
    });

    service.close();
    service.close();

    expect(removeEventListener).toHaveBeenCalledTimes(1);
  });
});
