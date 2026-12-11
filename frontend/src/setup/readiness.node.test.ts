import { describe, expect, it, vi } from "vitest";
import { getReadyReadyGet } from "@/types/api/sdk.gen";
import { pollNormalAppReadiness } from "./readiness";

vi.mock("@/types/api/sdk.gen", () => ({
  getReadyReadyGet: vi.fn(),
}));

describe("pollNormalAppReadiness", () => {
  it("uses the bounded default attempts and exponential poll interval", async () => {
    const request = vi.mocked(getReadyReadyGet);
    request.mockRejectedValue(new TypeError("normal app is not listening"));
    const sleep = vi.fn().mockResolvedValue(undefined);

    await expect(pollNormalAppReadiness({ sleep })).resolves.toBe("timeout");
    expect(request).toHaveBeenCalledTimes(20);
    expect(sleep).toHaveBeenCalledTimes(19);
    expect(sleep.mock.calls.slice(0, 5).map(([interval]) => interval)).toEqual([250, 500, 1000, 2000, 4000]);
    expect(sleep.mock.calls[18]?.[0]).toBe(4000);
  });

  it("continues through transient setup shutdown failures until normal readiness", async () => {
    const request = vi.mocked(getReadyReadyGet);
    request.mockRejectedValueOnce(new TypeError("connection reset"));
    request.mockResolvedValueOnce({ data: { status: "ready" }, error: undefined });
    const sleep = vi.fn().mockResolvedValue(undefined);

    await expect(pollNormalAppReadiness({ maxAttempts: 3, intervalMs: 10, sleep })).resolves.toBe("ready");
    expect(request).toHaveBeenCalledTimes(2);
    expect(sleep).toHaveBeenCalledWith(10, undefined);
  });

  it("stops at the bounded attempt deadline", async () => {
    const request = vi.mocked(getReadyReadyGet);
    request.mockRejectedValue(new TypeError("normal app is not listening"));
    const sleep = vi.fn().mockResolvedValue(undefined);

    await expect(pollNormalAppReadiness({ maxAttempts: 2, intervalMs: 10, sleep })).resolves.toBe("timeout");
    expect(request).toHaveBeenCalledTimes(2);
    expect(sleep).toHaveBeenCalledOnce();
  });

  it("treats a normal app 503 as not ready and continues polling", async () => {
    const request = vi.mocked(getReadyReadyGet);
    request.mockRejectedValueOnce({ status: 503 });
    request.mockResolvedValueOnce({ data: { status: "ready" }, error: undefined });
    const sleep = vi.fn().mockResolvedValue(undefined);

    await expect(pollNormalAppReadiness({ maxAttempts: 2, intervalMs: 10, sleep })).resolves.toBe("ready");
    expect(request).toHaveBeenCalledTimes(2);
  });

  it("does not treat a liveness-shaped response as normal readiness", async () => {
    const request = vi.mocked(getReadyReadyGet);
    request.mockResolvedValueOnce({ data: {}, error: undefined });
    request.mockResolvedValueOnce({ data: { status: "ready" }, error: undefined });
    const sleep = vi.fn().mockResolvedValue(undefined);

    await expect(pollNormalAppReadiness({ maxAttempts: 2, intervalMs: 10, sleep })).resolves.toBe("ready");
    expect(request).toHaveBeenCalledTimes(2);
  });

  it("turns an aborted wait into the bounded timeout result", async () => {
    const controller = new AbortController();
    const request = vi.mocked(getReadyReadyGet);
    request.mockRejectedValueOnce(new TypeError("normal app is not listening"));
    const sleep = vi.fn(
      (_milliseconds: number, signal?: AbortSignal) =>
        new Promise<void>((_resolve, reject) => {
          signal?.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")), { once: true });
        }),
    );

    const polling = pollNormalAppReadiness({ maxAttempts: 2, intervalMs: 10, sleep, signal: controller.signal });
    await vi.waitFor(() => expect(sleep).toHaveBeenCalledOnce());
    controller.abort();

    await expect(polling).resolves.toBe("timeout");
  });
});
