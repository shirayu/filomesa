import { describe, expect, it, vi } from "vitest";
import { clearReactPerformanceMeasures } from "./clearReactPerformanceMeasures";

describe("clearReactPerformanceMeasures", () => {
  const createEntry = (name: string, detail?: object): PerformanceEntry => {
    const entry: PerformanceEntry = {
      name,
      entryType: "measure",
      startTime: 0,
      duration: 1,
      toJSON: () => ({}),
    };
    if (detail !== undefined) {
      Object.defineProperty(entry, "detail", { value: detail });
    }
    return entry;
  };

  it("clears React component and track measures while preserving application measures", () => {
    const originalPerformance = globalThis.performance;
    const getEntriesByType = vi.fn();
    const clearMeasures = vi.fn();
    Object.defineProperty(globalThis, "performance", {
      configurable: true,
      value: Object.assign(Object.create(originalPerformance), { getEntriesByType, clearMeasures }),
    });

    const entries = [
      createEntry("\u200bMessageBody"),
      createEntry("Update", { devtools: { track: "Components ⚛" } }),
      createEntry("chat-request"),
    ];
    try {
      getEntriesByType.mockReturnValue(entries);

      clearReactPerformanceMeasures();

      expect(clearMeasures).toHaveBeenCalledTimes(2);
      expect(clearMeasures).toHaveBeenNthCalledWith(1, "\u200bMessageBody");
      expect(clearMeasures).toHaveBeenNthCalledWith(2, "Update");
    } finally {
      Object.defineProperty(globalThis, "performance", {
        configurable: true,
        value: originalPerformance,
      });
    }
  });

  it("does nothing when the performance entry API is unavailable", () => {
    const originalPerformance = globalThis.performance;
    const clearMeasures = vi.fn();
    Object.defineProperty(globalThis, "performance", {
      configurable: true,
      value: { clearMeasures },
    });

    try {
      clearReactPerformanceMeasures();
      expect(clearMeasures).not.toHaveBeenCalled();
    } finally {
      Object.defineProperty(globalThis, "performance", {
        configurable: true,
        value: originalPerformance,
      });
    }
  });
});
