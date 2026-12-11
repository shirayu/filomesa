import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { trustedCookieValue, trustedDurationMilliseconds } from "@/types/semantic-types.gen";
import { CsrfCookieNotStoredError, type CsrfLocks, createCsrfPreparation } from "./csrfPreparation";

const TIMEOUT_MS = trustedDurationMilliseconds(8_000);

const createHarness = (options: { locks?: CsrfLocks } = {}) => {
  let cookie: string | null = null;
  const pending: Array<{ signal: AbortSignal; finish: (storeCookie: boolean) => void }> = [];
  const fetchCsrf = vi.fn(
    (signal: AbortSignal) =>
      new Promise<void>((resolve, reject) => {
        signal.addEventListener("abort", () => {
          reject(signal.reason);
        });
        pending.push({
          signal,
          finish: (storeCookie) => {
            if (storeCookie) {
              cookie = "issued";
            }
            resolve();
          },
        });
      }),
  );
  const preparation = createCsrfPreparation({
    readCookie: () => (cookie === null ? null : trustedCookieValue(cookie)),
    fetchCsrf,
    timeoutMs: TIMEOUT_MS,
    lockName: "auth.csrf",
    locks: options.locks,
  });
  return {
    preparation,
    fetchCsrf,
    pending,
    setCookie: (value: string | null) => {
      cookie = value;
    },
  };
};

describe("createCsrfPreparation", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("does not call the server when the cookie already exists", async () => {
    const harness = createHarness();
    harness.setCookie("present");

    await harness.preparation.ensure();

    expect(harness.fetchCsrf).not.toHaveBeenCalled();
  });

  it("issues once for concurrent callers", async () => {
    const harness = createHarness();

    const waiters = [harness.preparation.ensure(), harness.preparation.ensure(), harness.preparation.ensure()];
    harness.pending[0]?.finish(true);
    await Promise.all(waiters);

    expect(harness.fetchCsrf).toHaveBeenCalledTimes(1);
  });

  it("throws a typed error when the cookie is still missing after the GET, then allows a new attempt", async () => {
    const harness = createHarness();

    const first = harness.preparation.ensure();
    harness.pending[0]?.finish(false);
    await expect(first).rejects.toBeInstanceOf(CsrfCookieNotStoredError);

    const second = harness.preparation.ensure();
    harness.pending[1]?.finish(true);
    await expect(second).resolves.toBeUndefined();
    expect(harness.fetchCsrf).toHaveBeenCalledTimes(2);
  });

  it("re-checks the cookie inside the cross-tab lock and skips the GET when another tab stored it", async () => {
    const harness = createHarness({
      locks: {
        request: async (_name, _options, callback) => {
          await Promise.resolve();
          harness.setCookie("from-other-tab");
          return callback();
        },
      },
    });

    await harness.preparation.ensure();

    expect(harness.fetchCsrf).not.toHaveBeenCalled();
  });

  it("lets one waiter abort without stopping the shared operation", async () => {
    const harness = createHarness();
    const abortedCaller = new AbortController();

    const aborted = harness.preparation.ensure({ signal: abortedCaller.signal });
    const other = harness.preparation.ensure();
    abortedCaller.abort();
    await expect(aborted).rejects.toBeDefined();

    expect(harness.pending[0]?.signal.aborted).toBe(false);
    harness.pending[0]?.finish(true);
    await expect(other).resolves.toBeUndefined();
    expect(harness.fetchCsrf).toHaveBeenCalledTimes(1);
  });

  it("rejects immediately for an already aborted caller without issuing", async () => {
    const harness = createHarness();

    await expect(harness.preparation.ensure({ signal: AbortSignal.abort() })).rejects.toBeDefined();

    expect(harness.fetchCsrf).not.toHaveBeenCalled();
  });

  it("aborts a stalled GET after the budget, does not report a missing cookie, and starts fresh next time", async () => {
    const harness = createHarness();

    const stalled = harness.preparation.ensure();
    const stalledResult = stalled.catch((error: unknown) => error);
    await vi.advanceTimersByTimeAsync(TIMEOUT_MS);

    const error = await stalledResult;
    expect(error).not.toBeInstanceOf(CsrfCookieNotStoredError);
    expect(harness.pending[0]?.signal.aborted).toBe(true);

    const next = harness.preparation.ensure();
    expect(harness.fetchCsrf).toHaveBeenCalledTimes(2);
    harness.pending[1]?.finish(true);
    await expect(next).resolves.toBeUndefined();
  });

  it("aborts a stalled lock wait after the budget and releases shared state", async () => {
    const request = vi.fn(
      (_name: string, options: { readonly signal: AbortSignal }) =>
        new Promise<never>((_resolve, reject) => {
          options.signal.addEventListener("abort", () => {
            reject(options.signal.reason);
          });
        }),
    );
    const harness = createHarness({ locks: { request } });

    const waiting = harness.preparation.ensure().catch((error: unknown) => error);
    await vi.advanceTimersByTimeAsync(TIMEOUT_MS);

    expect(await waiting).not.toBeInstanceOf(CsrfCookieNotStoredError);
    void harness.preparation.ensure().catch(() => undefined);
    expect(request).toHaveBeenCalledTimes(2);
  });
});
