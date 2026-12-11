import { describe, expect, it, vi } from "vitest";
import { buildCrossTabSourceId } from "@/test/utils/semantic-type-builders";
import { crossTabEventService, registerCrossTabEventService } from "./crossTabEventBus";
import type { CrossTabEventService } from "./crossTabEvents";

const createService = (): CrossTabEventService => ({
  sourceTabId: buildCrossTabSourceId("tab-a"),
  publish: vi.fn(),
  subscribe: vi.fn(() => vi.fn()),
  close: vi.fn(),
});

describe("crossTabEventBus", () => {
  it("warns once for repeated publish calls without a registered service", () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => undefined);

    crossTabEventService.publish({ type: "auth.logout", payload: {} });
    crossTabEventService.publish({ type: "auth.logout", payload: {} });

    expect(warn).toHaveBeenCalledTimes(1);
    expect(warn).toHaveBeenCalledWith(
      "crossTabEventService.publish() was called before CrossTabEventProvider registered a service.",
    );
  });

  it("warns once for repeated subscribe calls without a registered service", () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => undefined);
    const handler = vi.fn();

    crossTabEventService.subscribe("settings.changed", handler);
    crossTabEventService.subscribe("settings.changed", handler);

    expect(warn).toHaveBeenCalledTimes(1);
    expect(warn).toHaveBeenCalledWith(
      "crossTabEventService.subscribe() was called before CrossTabEventProvider registered a service.",
    );
  });

  it("keeps an older provider cleanup from unregistering the active service", () => {
    const firstService = createService();
    const secondService = createService();
    const unregisterFirst = registerCrossTabEventService(firstService);
    const unregisterSecond = registerCrossTabEventService(secondService);

    unregisterFirst();
    crossTabEventService.publish({ type: "auth.logout", payload: {} });

    expect(firstService.publish).not.toHaveBeenCalled();
    expect(secondService.publish).toHaveBeenCalledWith({ type: "auth.logout", payload: {} });

    unregisterSecond();
  });

  it("warns once for duplicate registration and resets after the active service unregisters", () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => undefined);
    const firstService = createService();
    const secondService = createService();
    const thirdService = createService();
    const fourthService = createService();
    const unregisterFirst = registerCrossTabEventService(firstService);
    const unregisterSecond = registerCrossTabEventService(secondService);

    const unregisterThirdInitial = registerCrossTabEventService(thirdService);
    expect(warn).toHaveBeenCalledTimes(1);

    unregisterFirst();
    unregisterSecond();
    unregisterThirdInitial();
    const unregisterThird = registerCrossTabEventService(thirdService);
    const unregisterFourth = registerCrossTabEventService(fourthService);

    expect(warn).toHaveBeenCalledTimes(2);

    unregisterThird();
    unregisterFourth();
  });

  it("turns publish and subscribe into no-ops after the active service unregisters", () => {
    const service = createService();
    const unregister = registerCrossTabEventService(service);
    unregister();

    expect(() => crossTabEventService.publish({ type: "settings.changed", payload: {} })).not.toThrow();
    expect(crossTabEventService.subscribe("settings.changed", vi.fn())).toEqual(expect.any(Function));
    expect(service.publish).not.toHaveBeenCalled();
    expect(service.subscribe).not.toHaveBeenCalled();
  });
});
