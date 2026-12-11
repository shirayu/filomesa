import { afterEach, describe, expect, it, vi } from "vitest";
import { getRefreshRetryDelay, getSecondsUntil } from "./tokenRefreshScheduler";

describe("getRefreshRetryDelay", () => {
  it("uses increasing retry delays and caps at the final delay", () => {
    expect(getRefreshRetryDelay(1)).toBe(10000);
    expect(getRefreshRetryDelay(2)).toBe(30000);
    expect(getRefreshRetryDelay(3)).toBe(60000);
    expect(getRefreshRetryDelay(4)).toBe(60000);
  });
});

describe("getSecondsUntil", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("returns null for absent and invalid expiry values", () => {
    expect(getSecondsUntil()).toBeNull();
    expect(getSecondsUntil(null)).toBeNull();
    expect(getSecondsUntil("not-a-date")).toBeNull();
  });

  it("returns whole non-negative seconds until expiry", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-07-31T00:00:00.000Z"));

    expect(getSecondsUntil("2026-07-31T00:02:05.999Z")).toBe(125);
    expect(getSecondsUntil("2026-07-30T23:59:59.999Z")).toBe(0);
  });
});
