import { afterEach, describe, expect, it, vi } from "vitest";
import { SERVICE_STORAGE_KEYS } from "@/constants/cache";
import { requireEventListener } from "@/test/utils/typed-test-fixtures";
import { createCrossTabEventService } from "./crossTabEvents";

const createRandomIdFactory = (...ids: string[]) => {
  let index = 0;
  return () => ids[index++] ?? `extra-${index}`;
};

const createMemorySessionStorage = (initial: Record<string, string> = {}) => {
  const values = new Map(Object.entries(initial));
  return {
    getItem: vi.fn((key: string) => values.get(key) ?? null),
    setItem: vi.fn((key: string, value: string) => {
      values.set(key, value);
    }),
    valueFor: (key: string) => values.get(key) ?? null,
  };
};

const createSharedStorageTransport = () => {
  const storedValues = new Map<string, string>();
  const listeners = new Map<string, EventListener>();
  const notifyOtherTabs = (sourceTab: string, event: StorageEvent): void => {
    for (const [tab, listener] of listeners) {
      if (tab !== sourceTab) {
        listener(event);
      }
    }
  };

  return {
    localStorageFor(tab: string) {
      return {
        setItem: vi.fn((key: string, value: string) => {
          const oldValue = storedValues.get(key) ?? null;
          storedValues.set(key, value);
          notifyOtherTabs(tab, new StorageEvent("storage", { key, oldValue, newValue: value }));
        }),
        removeItem: vi.fn((key: string) => {
          const oldValue = storedValues.get(key) ?? null;
          storedValues.delete(key);
          notifyOtherTabs(tab, new StorageEvent("storage", { key, oldValue, newValue: null }));
        }),
      };
    },
    windowFor(tab: string) {
      return {
        addEventListener: vi.fn((_type: string, listener: EventListenerOrEventListenerObject) => {
          listeners.set(tab, requireEventListener(listener));
        }),
        removeEventListener: vi.fn(() => {
          listeners.delete(tab);
        }),
      };
    },
  };
};

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("private storage-sentinel transport", () => {
  it("delivers a published event to another tab without same-tab dispatch", () => {
    const transport = createSharedStorageTransport();
    const storageA = transport.localStorageFor("tab-a");
    const storageB = transport.localStorageFor("tab-b");
    const serviceA = createCrossTabEventService({
      broadcastChannelFactory: null,
      windowRef: transport.windowFor("tab-a"),
      localStorageRef: storageA,
      sessionStorageRef: createMemorySessionStorage(),
      randomId: createRandomIdFactory("tab-a", "event-1"),
      navigationType: () => "navigate",
      now: () => 100,
    });
    const serviceB = createCrossTabEventService({
      broadcastChannelFactory: null,
      windowRef: transport.windowFor("tab-b"),
      localStorageRef: storageB,
      sessionStorageRef: createMemorySessionStorage(),
      randomId: createRandomIdFactory("tab-b"),
      navigationType: () => "navigate",
      now: () => 100,
    });
    const sameTabHandler = vi.fn();
    const otherTabHandler = vi.fn();

    serviceA.subscribe("auth.logout", sameTabHandler);
    serviceB.subscribe("auth.logout", otherTabHandler);
    serviceA.publish({ type: "auth.logout", payload: {} });

    expect(sameTabHandler).not.toHaveBeenCalled();
    expect(otherTabHandler).toHaveBeenCalledTimes(1);
    expect(otherTabHandler).toHaveBeenCalledWith(
      expect.objectContaining({
        crossTabEventId: "event-1",
        sourceTabId: "tab-a",
        type: "auth.logout",
        createdAt: 100,
        payload: {},
      }),
    );
    expect(storageA.setItem).toHaveBeenCalledWith(
      SERVICE_STORAGE_KEYS.CROSS_TAB_EVENT_SENTINEL,
      expect.stringContaining('"crossTabEventId":"event-1"'),
    );
    expect(storageA.removeItem).toHaveBeenCalledWith(SERVICE_STORAGE_KEYS.CROSS_TAB_EVENT_SENTINEL);

    serviceA.close();
    serviceB.close();
  });

  it("uses the storage transport when BroadcastChannel construction fails", () => {
    const localStorageRef = {
      setItem: vi.fn(),
      removeItem: vi.fn(),
    };
    const addEventListener = vi.fn();
    const service = createCrossTabEventService({
      broadcastChannelFactory: () => {
        throw new Error("BroadcastChannel unavailable");
      },
      windowRef: { addEventListener, removeEventListener: vi.fn() },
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
    expect(addEventListener).toHaveBeenCalledWith("storage", expect.any(Function));
    service.close();
  });

  it("uses the storage transport when BroadcastChannel is not available", () => {
    vi.stubGlobal("BroadcastChannel", undefined);
    const localStorageRef = { setItem: vi.fn(), removeItem: vi.fn() };
    const addEventListener = vi.fn();
    const service = createCrossTabEventService({
      windowRef: { addEventListener, removeEventListener: vi.fn() },
      localStorageRef,
      randomId: createRandomIdFactory("tab-a", "event-1"),
      navigationType: () => "navigate",
      now: () => 100,
    });

    expect(() => service.publish({ type: "auth.logout", payload: {} })).not.toThrow();
    expect(addEventListener).toHaveBeenCalledWith("storage", expect.any(Function));
    expect(localStorageRef.setItem).toHaveBeenCalledWith(
      SERVICE_STORAGE_KEYS.CROSS_TAB_EVENT_SENTINEL,
      expect.stringContaining('"crossTabEventId":"event-1"'),
    );
    service.close();
  });

  it("ignores unrelated and malformed StorageEvents before subscriber dispatch", () => {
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
      now: () => 100,
    });
    const handler = vi.fn();
    service.subscribe("auth.logout", handler);

    storageListener(new Event("storage"));
    storageListener(
      new StorageEvent("storage", {
        key: "unrelated-key",
        newValue: JSON.stringify({
          crossTabEventId: "event-unrelated",
          sourceTabId: "tab-b",
          type: "auth.logout",
          createdAt: 100,
          payload: {},
        }),
      }),
    );
    storageListener(
      new StorageEvent("storage", {
        key: SERVICE_STORAGE_KEYS.CROSS_TAB_EVENT_SENTINEL,
        newValue: "not-json",
      }),
    );

    expect(handler).not.toHaveBeenCalled();
    service.close();
  });

  it("parses a native StorageEvent into a validated event envelope", () => {
    let storageListener = (_event: Event): void => undefined;
    let storedValue: string | null = null;
    const localStorageRef = {
      setItem: vi.fn((_key: string, value: string) => {
        storedValue = value;
      }),
      removeItem: vi.fn(),
    };
    const serviceA = createCrossTabEventService({
      broadcastChannelFactory: null,
      localStorageRef,
      randomId: createRandomIdFactory("tab-a", "event-1"),
      navigationType: () => "navigate",
      now: () => 100,
    });
    const serviceB = createCrossTabEventService({
      broadcastChannelFactory: null,
      windowRef: {
        addEventListener: vi.fn((_type: string, listener: EventListenerOrEventListenerObject) => {
          storageListener = requireEventListener(listener);
        }),
        removeEventListener: vi.fn(),
      },
      randomId: createRandomIdFactory("tab-b"),
      navigationType: () => "navigate",
      now: () => 100,
    });
    const handler = vi.fn();

    serviceB.subscribe("auth.refreshed", handler);
    serviceA.publish({ type: "auth.refreshed", payload: {} });
    storageListener(
      new StorageEvent("storage", {
        key: SERVICE_STORAGE_KEYS.CROSS_TAB_EVENT_SENTINEL,
        newValue: storedValue,
      }),
    );

    expect(handler).toHaveBeenCalledWith({
      crossTabEventId: "event-1",
      sourceTabId: "tab-a",
      type: "auth.refreshed",
      createdAt: 100,
      payload: {},
    });
    expect(localStorageRef.removeItem).toHaveBeenCalledWith(SERVICE_STORAGE_KEYS.CROSS_TAB_EVENT_SENTINEL);

    serviceA.close();
    serviceB.close();
  });
});

describe("sourceTabId storage lifecycle", () => {
  it("keeps the stored ID on reload and rotates copied IDs for new navigation", () => {
    const tabIdKey = SERVICE_STORAGE_KEYS.CROSS_TAB_EVENT_TAB_ID;
    const reloadStorage = createMemorySessionStorage({ [tabIdKey]: "tab-a" });
    const duplicateStorage = createMemorySessionStorage({ [tabIdKey]: "tab-a" });
    const newTabStorage = createMemorySessionStorage();

    const reloadService = createCrossTabEventService({
      broadcastChannelFactory: null,
      sessionStorageRef: reloadStorage,
      randomId: createRandomIdFactory("unused"),
      navigationType: () => "reload",
    });
    const duplicateService = createCrossTabEventService({
      broadcastChannelFactory: null,
      sessionStorageRef: duplicateStorage,
      randomId: createRandomIdFactory("tab-b"),
      navigationType: () => "navigate",
    });
    const newTabService = createCrossTabEventService({
      broadcastChannelFactory: null,
      sessionStorageRef: newTabStorage,
      randomId: createRandomIdFactory("tab-c"),
      navigationType: () => "navigate",
    });

    expect(reloadService.sourceTabId).toBe("tab-a");
    expect(duplicateService.sourceTabId).toBe("tab-b");
    expect(duplicateStorage.valueFor(tabIdKey)).toBe("tab-b");
    expect(newTabService.sourceTabId).toBe("tab-c");

    reloadService.close();
    duplicateService.close();
    newTabService.close();
  });

  it("rotates a stored ID when navigation type is unavailable", () => {
    const tabIdKey = SERVICE_STORAGE_KEYS.CROSS_TAB_EVENT_TAB_ID;
    const storage = createMemorySessionStorage({ [tabIdKey]: "tab-a" });

    const service = createCrossTabEventService({
      broadcastChannelFactory: null,
      sessionStorageRef: storage,
      randomId: createRandomIdFactory("tab-b"),
      navigationType: () => null,
    });

    expect(service.sourceTabId).toBe("tab-b");
    expect(storage.valueFor(tabIdKey)).toBe("tab-b");

    service.close();
  });

  it("uses a volatile ID when sessionStorage access fails", () => {
    const sessionStorageRef = {
      getItem: vi.fn(() => {
        throw new Error("session storage unavailable");
      }),
      setItem: vi.fn(() => {
        throw new Error("session storage unavailable");
      }),
    };

    const service = createCrossTabEventService({
      broadcastChannelFactory: null,
      sessionStorageRef,
      randomId: createRandomIdFactory("tab-a"),
      navigationType: () => "reload",
    });

    expect(service.sourceTabId).toBe("tab-a");
    expect(sessionStorageRef.getItem).toHaveBeenCalledWith(SERVICE_STORAGE_KEYS.CROSS_TAB_EVENT_TAB_ID);
    expect(sessionStorageRef.setItem).toHaveBeenCalledWith(SERVICE_STORAGE_KEYS.CROSS_TAB_EVENT_TAB_ID, "tab-a");

    service.close();
  });
});
