import { render } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildCrossTabSourceId } from "@/test/utils/semantic-type-builders";
import { CrossTabEventProvider } from "./CrossTabEventProvider";
import { crossTabEventService } from "./crossTabEventBus";
import type { CrossTabEventService } from "./crossTabEvents";

// The canonical composition is one app-global CrossTabEventProvider (see App.tsx and the
// App composition test); these tests pin the Provider's share of that contract: one service
// registration per mount, unregister-before-close teardown, and an older Provider's cleanup
// never clearing a newer active service. The real bus register/unregister logic runs
// unmocked; only the transport factory is replaced so calls are observable.
const providerContractState = vi.hoisted(() => {
  const createdServices: CrossTabEventService[] = [];
  const lifecycleSequence: string[] = [];
  return { createdServices, lifecycleSequence };
});

vi.mock("./crossTabEvents", async (importOriginal) => {
  const actual = await importOriginal<typeof import("./crossTabEvents")>();
  return {
    ...actual,
    createCrossTabEventService: (): CrossTabEventService => {
      const service: CrossTabEventService = {
        sourceTabId: buildCrossTabSourceId(`provider-tab-${providerContractState.createdServices.length + 1}`),
        publish: vi.fn(),
        subscribe: vi.fn(() => () => undefined),
        close: vi.fn(() => {
          providerContractState.lifecycleSequence.push("close");
        }),
      };
      providerContractState.createdServices.push(service);
      return service;
    },
  };
});

vi.mock("./crossTabEventBus", async (importOriginal) => {
  const actual = await importOriginal<typeof import("./crossTabEventBus")>();
  return {
    ...actual,
    registerCrossTabEventService: (service: CrossTabEventService): (() => void) => {
      providerContractState.lifecycleSequence.push("register");
      const unregister = actual.registerCrossTabEventService(service);
      return () => {
        providerContractState.lifecycleSequence.push("unregister");
        unregister();
      };
    },
  };
});

const createdServiceAt = (index: number): CrossTabEventService => {
  const service = providerContractState.createdServices[index];
  expect(service).toBeDefined();
  return service!;
};

describe("CrossTabEventProvider", () => {
  beforeEach(() => {
    providerContractState.createdServices = [];
    providerContractState.lifecycleSequence = [];
  });

  it("registers the created transport service on mount and routes bus publishes to it", () => {
    render(
      <CrossTabEventProvider>
        <div>provider child</div>
      </CrossTabEventProvider>,
    );

    expect(providerContractState.createdServices).toHaveLength(1);
    expect(providerContractState.lifecycleSequence).toEqual(["register"]);

    crossTabEventService.publish({ type: "auth.logout", payload: {} });

    const publish = vi.mocked(createdServiceAt(0).publish);
    expect(publish).toHaveBeenCalledTimes(1);
    expect(publish).toHaveBeenCalledWith({ type: "auth.logout", payload: {} });
  });

  it("unregisters before closing the service on unmount", () => {
    const view = render(
      <CrossTabEventProvider>
        <div>provider child</div>
      </CrossTabEventProvider>,
    );

    view.unmount();

    expect(providerContractState.lifecycleSequence).toEqual(["register", "unregister", "close"]);
    const service = createdServiceAt(0);
    expect(vi.mocked(service.close)).toHaveBeenCalledTimes(1);

    crossTabEventService.publish({ type: "auth.logout", payload: {} });
    expect(vi.mocked(service.publish)).not.toHaveBeenCalled();
  });

  it("keeps the newer active service when an older Provider unmounts", () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => undefined);
    const firstView = render(
      <CrossTabEventProvider>
        <div>first provider</div>
      </CrossTabEventProvider>,
    );
    const secondView = render(
      <CrossTabEventProvider>
        <div>second provider</div>
      </CrossTabEventProvider>,
    );

    // Duplicate registration follows the dev-only warning contract.
    expect(warn).toHaveBeenCalledWith(
      "Multiple CrossTabEventProvider instances registered a service; the latest service is active.",
    );

    firstView.unmount();

    crossTabEventService.publish({ type: "settings.changed", payload: {} });

    const firstPublish = vi.mocked(createdServiceAt(0).publish);
    const secondService = createdServiceAt(1);
    const secondPublish = vi.mocked(secondService.publish);
    expect(firstPublish).not.toHaveBeenCalled();
    expect(vi.mocked(createdServiceAt(0).close)).toHaveBeenCalledTimes(1);
    expect(secondPublish).toHaveBeenCalledTimes(1);
    expect(secondPublish).toHaveBeenCalledWith({ type: "settings.changed", payload: {} });

    secondView.unmount();

    expect(vi.mocked(secondService.close)).toHaveBeenCalledTimes(1);
    crossTabEventService.publish({ type: "settings.changed", payload: {} });
    expect(secondPublish).toHaveBeenCalledTimes(1);
  });
});
