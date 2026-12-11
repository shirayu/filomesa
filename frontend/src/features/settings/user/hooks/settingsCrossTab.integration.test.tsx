import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useSettingMutations } from "@/hooks/useSettingMutations";
import { UserSettingProvider, useUserSetting } from "@/hooks/useUserSetting";
import { type CrossTabEventService, createCrossTabEventService } from "@/services/crossTabEvents";

const runtime = vi.hoisted(() => ({
  activeTabA: true,
  services: new Map<string, CrossTabEventService>(),
}));

const mocks = vi.hoisted(() => ({
  getSettings: vi.fn(),
  updateDisplaySetting: vi.fn(),
  recoverAuthThenRetry: vi.fn(),
}));

vi.mock("@/hooks/useUserSetting", async () => {
  const actual = await vi.importActual<typeof import("@/hooks/useUserSetting")>("@/hooks/useUserSetting");
  return actual;
});

vi.mock("@/hooks/api/authRecovery", () => ({
  recoverAuthThenRetry: (...args: unknown[]) => mocks.recoverAuthThenRetry(...args),
}));

vi.mock("@/lib/api-client", () => ({
  apiClient: { name: "api-client" },
}));

vi.mock("@/services/crossTabEventBus", () => ({
  crossTabEventService: {
    publish: (event: Parameters<CrossTabEventService["publish"]>[0]) => {
      runtime.services.get(runtime.activeTabA ? "tabA" : "tabB")?.publish(event);
    },
    subscribe: (
      type: Parameters<CrossTabEventService["subscribe"]>[0],
      handler: Parameters<CrossTabEventService["subscribe"]>[1],
    ) => runtime.services.get(runtime.activeTabA ? "tabA" : "tabB")?.subscribe(type, handler) ?? (() => undefined),
  },
}));

vi.mock("@/types/api", () => ({
  getUserSettingsApiUsersMeSettingsGet: (...args: unknown[]) => mocks.getSettings(...args),
  updateDisplaySettingsApiUsersMeSettingsDisplayPut: (...args: unknown[]) => mocks.updateDisplaySetting(...args),
  updateChatSettingsApiUsersMeSettingsChatPut: vi.fn(),
  updateAttachmentsSettingsApiUsersMeSettingsAttachmentsPut: vi.fn(),
  updateNotificationsSettingsApiUsersMeSettingsNotificationsPut: vi.fn(),
  updateModelRuntimeSettingsApiUsersMeSettingsModelRuntimePut: vi.fn(),
  updateModelUserMetadataApiUsersMeModelsMetadataPut: vi.fn(),
}));

class MockBroadcastChannel {
  static channels = new Map<string, Set<MockBroadcastChannel>>();
  static messages: unknown[] = [];

  onmessage: ((event: MessageEvent<unknown>) => void) | null = null;

  constructor(private readonly name: string) {
    const channels = MockBroadcastChannel.channels.get(name) ?? new Set<MockBroadcastChannel>();
    channels.add(this);
    MockBroadcastChannel.channels.set(name, channels);
  }

  postMessage(data: unknown): void {
    MockBroadcastChannel.messages.push(data);
    for (const channel of MockBroadcastChannel.channels.get(this.name) ?? []) {
      if (channel !== this) {
        channel.onmessage?.(new MessageEvent("message", { data }));
      }
    }
  }

  close(): void {
    MockBroadcastChannel.channels.get(this.name)?.delete(this);
  }

  static postExternalMessage(data: unknown): void {
    for (const channel of MockBroadcastChannel.channels.get("app.crossTabEvents") ?? []) {
      channel.onmessage?.(new MessageEvent("message", { data }));
    }
  }
}

const createRandomIdFactory = (...ids: string[]) => {
  let index = 0;
  return () => ids[index++] ?? `extra-${index}`;
};

const createSettingSnapshot = (timezone: string) => ({
  settings: { display: { timezone } },
  model_preferences: null,
});

const createDeferred = <T,>() => {
  let resolve: (value: T) => void = () => undefined;
  const promise = new Promise<T>((resolvePromise) => {
    resolve = resolvePromise;
  });
  return { promise, resolve };
};

const SettingProbe = ({ onSetting }: { onSetting: (timezone: string) => void }) => {
  const { setting } = useUserSetting();
  onSetting(setting.settings.display.timezone);
  return null;
};

const MutationProbe = () => {
  const { updateDisplaySetting } = useSettingMutations();
  return (
    <button type="button" onClick={() => void updateDisplaySetting({ timezone: "localtime" })}>
      Save from tab A
    </button>
  );
};

const renderSettingRuntime = (children: ReactNode) => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <UserSettingProvider>{children}</UserSettingProvider>
    </QueryClientProvider>,
  );
};

describe("settings cross-tab convergence", () => {
  beforeEach(() => {
    runtime.activeTabA = true;
    runtime.services.clear();
    mocks.getSettings.mockReset();
    mocks.updateDisplaySetting.mockReset();
    mocks.recoverAuthThenRetry.mockReset();
    mocks.recoverAuthThenRetry.mockImplementation(
      async (_authRecoveryService, _queryClient, request: () => Promise<unknown>) => request(),
    );
    MockBroadcastChannel.channels.clear();
    MockBroadcastChannel.messages = [];
  });

  afterEach(() => {
    for (const service of runtime.services.values()) {
      service.close();
    }
    runtime.services.clear();
  });

  it("publishes from tab A and reloads tab B from backend state", async () => {
    let persistedSetting = createSettingSnapshot("UTC");
    mocks.getSettings.mockImplementation(async () => ({ data: persistedSetting }));
    mocks.updateDisplaySetting.mockImplementation(async ({ body }: { body: { timezone: string } }) => {
      persistedSetting = {
        ...persistedSetting,
        settings: {
          ...persistedSetting.settings,
          display: { ...persistedSetting.settings.display, ...body },
        },
      };
      return { data: persistedSetting };
    });

    const serviceA = createCrossTabEventService({
      broadcastChannelFactory: (name) => new MockBroadcastChannel(name),
      randomId: createRandomIdFactory("tab-a", "event-a-1", "event-a-2", "event-a-3"),
      navigationType: () => "navigate",
      now: () => 1_000,
    });
    const serviceB = createCrossTabEventService({
      broadcastChannelFactory: (name) => new MockBroadcastChannel(name),
      randomId: createRandomIdFactory("tab-b"),
      navigationType: () => "navigate",
      now: () => 1_000,
    });
    runtime.services.set("tabA", serviceA);
    runtime.services.set("tabB", serviceB);

    const observedTabB: string[] = [];
    runtime.activeTabA = false;
    const tabB = renderSettingRuntime(<SettingProbe onSetting={(timezone) => observedTabB.push(timezone)} />);
    await waitFor(() => expect(observedTabB.at(-1)).toBe("UTC"));

    runtime.activeTabA = true;
    const tabA = renderSettingRuntime(<MutationProbe />);
    await waitFor(() => expect(mocks.getSettings).toHaveBeenCalledTimes(2));

    await tabA.findByRole("button", { name: "Save from tab A" }).then((button) => button.click());

    await waitFor(() => expect(observedTabB.at(-1)).toBe("localtime"));
    expect(mocks.getSettings).toHaveBeenCalledTimes(3);
    expect(MockBroadcastChannel.messages).toHaveLength(1);
    expect(MockBroadcastChannel.messages[0]).toMatchObject({
      sourceTabId: "tab-a",
      type: "settings.changed",
      payload: {},
    });
    expect(serviceA).not.toBe(serviceB);
    expect(serviceA.sourceTabId).not.toBe(serviceB.sourceTabId);

    MockBroadcastChannel.postExternalMessage({
      crossTabEventId: "event-attacker",
      sourceTabId: "tab-attacker",
      createdAt: 1_000,
      type: "settings.changed",
      payload: { timezone: "attacker-value" },
    });
    await new Promise<void>((resolve) => queueMicrotask(resolve));
    expect(observedTabB.at(-1)).toBe("localtime");
    expect(mocks.getSettings).toHaveBeenCalledTimes(3);

    tabA.unmount();
    tabB.unmount();
  });

  it("discards an older tab B reload after a newer hint starts", async () => {
    mocks.getSettings.mockResolvedValue({ data: createSettingSnapshot("UTC") });
    const serviceA = createCrossTabEventService({
      broadcastChannelFactory: (name) => new MockBroadcastChannel(name),
      randomId: createRandomIdFactory("tab-a", "event-a-1", "event-a-2"),
      navigationType: () => "navigate",
      now: () => 1_000,
    });
    const serviceB = createCrossTabEventService({
      broadcastChannelFactory: (name) => new MockBroadcastChannel(name),
      randomId: createRandomIdFactory("tab-b"),
      navigationType: () => "navigate",
      now: () => 1_000,
    });
    runtime.services.set("tabA", serviceA);
    runtime.services.set("tabB", serviceB);

    const observedTabB: string[] = [];
    runtime.activeTabA = false;
    const tabB = renderSettingRuntime(<SettingProbe onSetting={(timezone) => observedTabB.push(timezone)} />);
    await waitFor(() => expect(observedTabB.at(-1)).toBe("UTC"));

    const olderReload = createDeferred<{ data: ReturnType<typeof createSettingSnapshot> }>();
    const newerReload = createDeferred<{ data: ReturnType<typeof createSettingSnapshot> }>();
    mocks.getSettings
      .mockImplementationOnce(() => olderReload.promise)
      .mockImplementationOnce(() => newerReload.promise);

    serviceA.publish({ type: "settings.changed", payload: {} });
    await waitFor(() => expect(mocks.getSettings).toHaveBeenCalledTimes(2));
    serviceA.publish({ type: "settings.changed", payload: {} });
    await waitFor(() => expect(mocks.getSettings).toHaveBeenCalledTimes(3));

    newerReload.resolve({ data: createSettingSnapshot("newer-backend-value") });
    await waitFor(() => expect(observedTabB.at(-1)).toBe("newer-backend-value"));

    olderReload.resolve({ data: createSettingSnapshot("older-backend-value") });
    await new Promise<void>((resolve) => queueMicrotask(resolve));
    expect(observedTabB.at(-1)).toBe("newer-backend-value");

    tabB.unmount();
  });
});
