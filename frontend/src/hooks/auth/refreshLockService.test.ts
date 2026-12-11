import { beforeEach, describe, expect, it, vi } from "vitest";
import { SERVICE_STORAGE_KEYS } from "@/constants/cache";
import {
  createRefreshLockService,
  REFRESH_LOCK_LEASE_TTL_MS,
  REFRESH_LOCK_POLL_MS,
  REFRESH_LOCK_RENEWAL_MS,
  REFRESH_LOCK_WAIT_TIMEOUT_MS,
} from "@/hooks/auth/refreshLockService";
import { requireAbortSignalOptions, requireLockCallback } from "@/test/utils/typed-test-fixtures";

const createDeferred = <T>() => {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((innerResolve) => {
    resolve = innerResolve;
  });
  return { promise, resolve };
};

const createMemoryStorage = (): Pick<Storage, "getItem" | "removeItem" | "setItem"> => {
  const values = new Map<string, string>();
  return {
    getItem: (key: string) => values.get(key) ?? null,
    setItem: (key: string, value: string) => {
      values.set(key, value);
    },
    removeItem: (key: string) => {
      values.delete(key);
    },
  };
};

const createLockManager = ({ immediatelyAvailable }: { immediatelyAvailable: boolean }) => {
  const request = vi.fn(async (_name: string, optionsOrCallback: unknown, maybeCallback?: unknown) => {
    if (typeof optionsOrCallback === "function") {
      return await requireLockCallback(optionsOrCallback)({ name: "auth.refresh" });
    }
    if (
      typeof optionsOrCallback === "object" &&
      optionsOrCallback !== null &&
      "signal" in optionsOrCallback &&
      !("ifAvailable" in optionsOrCallback)
    ) {
      return await requireLockCallback(maybeCallback)({ name: "auth.refresh" });
    }
    const callback = requireLockCallback(maybeCallback);
    if (!immediatelyAvailable) {
      return await callback(null);
    }
    return await callback({ name: "auth.refresh" });
  });
  return { request };
};

describe("refreshLockService", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  it("uses navigator.locks before the fallback lease", async () => {
    const { request } = createLockManager({ immediatelyAvailable: true });
    const storage = createMemoryStorage();
    const service = createRefreshLockService({ locks: { request }, localStorageRef: storage });

    await expect(
      service.runExclusive(async ({ acquired, acquiredAfterWait }) => `${acquired}:${acquiredAfterWait}`),
    ).resolves.toBe("true:false");

    expect(request).toHaveBeenCalledOnce();
    expect(request).toHaveBeenCalledWith("auth.refresh", { ifAvailable: true }, expect.any(Function));
  });

  it("uses the lease when the runtime does not provide Web Locks", async () => {
    const storage = createMemoryStorage();
    vi.stubGlobal("navigator", {});
    vi.stubGlobal("localStorage", storage);

    try {
      const service = createRefreshLockService({ randomId: () => "tab-a" });

      await expect(service.runExclusive(async ({ acquired }) => acquired)).resolves.toBe(true);

      expect(storage.getItem(SERVICE_STORAGE_KEYS.REFRESH_LEASE_LOCK)).toBeNull();
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("waits for the blocking navigator.locks request when immediate acquisition is unavailable", async () => {
    const { request } = createLockManager({ immediatelyAvailable: false });
    const service = createRefreshLockService({ locks: { request }, localStorageRef: null });

    await expect(
      service.runExclusive(async ({ acquired, acquiredAfterWait }) => `${acquired}:${acquiredAfterWait}`),
    ).resolves.toBe("true:true");

    expect(request).toHaveBeenCalledTimes(2);
  });

  it("does not re-invoke the callback when the immediately acquired lock resolves to a falsy value", async () => {
    const { request } = createLockManager({ immediatelyAvailable: true });
    const service = createRefreshLockService({ locks: { request }, localStorageRef: null });
    const callback = vi.fn(async () => null);

    await expect(service.runExclusive(callback)).resolves.toBeNull();

    expect(callback).toHaveBeenCalledTimes(1);
    expect(request).toHaveBeenCalledTimes(1);
  });

  it("propagates a callback error from the blocking lock without re-invoking the callback", async () => {
    const { request } = createLockManager({ immediatelyAvailable: false });
    const service = createRefreshLockService({ locks: { request }, localStorageRef: null });
    const callback = vi.fn(async () => {
      throw new Error("refresh failed");
    });

    await expect(service.runExclusive(callback)).rejects.toThrow("refresh failed");
    expect(callback).toHaveBeenCalledTimes(1);
  });

  it("runs without treating an immediate navigator.locks failure as a security boundary", async () => {
    const request = vi.fn(async () => {
      throw new Error("locks unavailable");
    });
    const service = createRefreshLockService({ locks: { request }, localStorageRef: null });

    await expect(
      service.runExclusive(async ({ acquired, acquiredAfterWait }) => `${acquired}:${acquiredAfterWait}`),
    ).resolves.toBe("false:false");
  });

  it("runs without treating a blocking navigator.locks failure as a security boundary after waiting", async () => {
    const request = vi.fn(async (_name: string, optionsOrCallback: unknown, maybeCallback?: unknown) => {
      if (
        typeof optionsOrCallback === "function" ||
        (typeof optionsOrCallback === "object" &&
          optionsOrCallback !== null &&
          "signal" in optionsOrCallback &&
          !("ifAvailable" in optionsOrCallback))
      ) {
        throw new Error("blocking lock failed");
      }
      const callback = requireLockCallback(maybeCallback);
      return await callback(null);
    });
    const service = createRefreshLockService({ locks: { request }, localStorageRef: null });

    await expect(
      service.runExclusive(async ({ acquired, acquiredAfterWait }) => `${acquired}:${acquiredAfterWait}`),
    ).resolves.toBe("false:true");
    expect(request).toHaveBeenCalledTimes(2);
  });

  it("times out a pending blocking navigator.locks request and runs without the lock", async () => {
    const request = vi.fn(async (_name: string, optionsOrCallback: unknown, maybeCallback?: unknown) => {
      if (typeof optionsOrCallback === "object" && optionsOrCallback !== null && "ifAvailable" in optionsOrCallback) {
        const callback = requireLockCallback(maybeCallback);
        return await callback(null);
      }
      const { signal } = requireAbortSignalOptions(optionsOrCallback);
      return await new Promise((_, reject) => {
        signal.addEventListener(
          "abort",
          () => {
            reject(new DOMException("Lock wait timed out.", "AbortError"));
          },
          { once: true },
        );
      });
    });
    const service = createRefreshLockService({ locks: { request }, localStorageRef: null });
    const run = service.runExclusive(async ({ acquired, acquiredAfterWait }) => `${acquired}:${acquiredAfterWait}`);

    await Promise.resolve();
    await vi.advanceTimersByTimeAsync(REFRESH_LOCK_WAIT_TIMEOUT_MS);

    await expect(run).resolves.toBe("false:true");
    expect(request).toHaveBeenCalledTimes(2);
    expect(request).toHaveBeenLastCalledWith("auth.refresh", { signal: expect.any(AbortSignal) }, expect.any(Function));
  });

  it("serializes concurrent fallback lease holders and marks the waiter", async () => {
    const storage = createMemoryStorage();
    const firstRefresh = createDeferred<string>();
    const serviceA = createRefreshLockService({ locks: null, localStorageRef: storage, randomId: () => "tab-a" });
    const serviceB = createRefreshLockService({ locks: null, localStorageRef: storage, randomId: () => "tab-b" });

    const first = serviceA.runExclusive(async ({ acquiredAfterWait }) => {
      await firstRefresh.promise;
      return acquiredAfterWait;
    });
    await Promise.resolve();

    const second = serviceB.runExclusive(async ({ acquired, acquiredAfterWait }) => `${acquired}:${acquiredAfterWait}`);
    await Promise.resolve();
    expect(storage.getItem(SERVICE_STORAGE_KEYS.REFRESH_LEASE_LOCK)).toContain("tab-a");

    firstRefresh.resolve("done");
    await expect(first).resolves.toBe(false);
    await vi.advanceTimersByTimeAsync(50);

    await expect(second).resolves.toBe("true:true");
    expect(storage.getItem(SERVICE_STORAGE_KEYS.REFRESH_LEASE_LOCK)).toBeNull();
  });

  it("keeps a cancelled holder lease until callback completion and preserves a replacement holder", async () => {
    const storage = createMemoryStorage();
    const logoutController = new AbortController();
    const callbackFinished = createDeferred<void>();
    const serviceA = createRefreshLockService({ locks: null, localStorageRef: storage, randomId: () => "tab-a" });
    const serviceB = createRefreshLockService({ locks: null, localStorageRef: storage, randomId: () => "tab-b" });

    const first = serviceA.runExclusive(async () => {
      await new Promise<void>((resolve) => {
        logoutController.signal.addEventListener("abort", () => resolve(), { once: true });
      });
      await callbackFinished.promise;
      return "cancelled";
    });
    await Promise.resolve();

    const second = serviceB.runExclusive(async ({ acquired, acquiredAfterWait }) => `${acquired}:${acquiredAfterWait}`);
    await Promise.resolve();
    expect(storage.getItem(SERVICE_STORAGE_KEYS.REFRESH_LEASE_LOCK)).toContain("tab-a");

    logoutController.abort();
    await Promise.resolve();
    expect(storage.getItem(SERVICE_STORAGE_KEYS.REFRESH_LEASE_LOCK)).toContain("tab-a");

    storage.setItem(
      SERVICE_STORAGE_KEYS.REFRESH_LEASE_LOCK,
      JSON.stringify({
        refreshLeaseHolderId: "tab-b",
        expiresAt: Date.now() + REFRESH_LOCK_LEASE_TTL_MS,
        updatedAt: Date.now(),
      }),
    );
    callbackFinished.resolve();

    await expect(first).resolves.toBe("cancelled");
    expect(storage.getItem(SERVICE_STORAGE_KEYS.REFRESH_LEASE_LOCK)).toContain("tab-b");
    await vi.advanceTimersByTimeAsync(REFRESH_LOCK_POLL_MS);
    await expect(second).resolves.toBe("true:true");
    expect(storage.getItem(SERVICE_STORAGE_KEYS.REFRESH_LEASE_LOCK)).toBeNull();
  });

  it("renews a long-running fallback lease and cleans it up on completion", async () => {
    const storage = createMemoryStorage();
    const refresh = createDeferred<void>();
    const service = createRefreshLockService({ locks: null, localStorageRef: storage, randomId: () => "tab-a" });

    const run = service.runExclusive(async () => {
      await refresh.promise;
      return "done";
    });
    await Promise.resolve();

    const initialLease = JSON.parse(storage.getItem(SERVICE_STORAGE_KEYS.REFRESH_LEASE_LOCK) ?? "{}");
    await vi.advanceTimersByTimeAsync(REFRESH_LOCK_RENEWAL_MS + 1);
    const renewedLease = JSON.parse(storage.getItem(SERVICE_STORAGE_KEYS.REFRESH_LEASE_LOCK) ?? "{}");

    expect(renewedLease.expiresAt).toBeGreaterThan(initialLease.expiresAt);

    refresh.resolve();
    await expect(run).resolves.toBe("done");
    expect(storage.getItem(SERVICE_STORAGE_KEYS.REFRESH_LEASE_LOCK)).toBeNull();
  });

  it("takes over stale fallback leases", async () => {
    const storage = createMemoryStorage();
    storage.setItem(
      SERVICE_STORAGE_KEYS.REFRESH_LEASE_LOCK,
      JSON.stringify({
        refreshLeaseHolderId: "stale-tab",
        expiresAt: Date.now() - 1,
        updatedAt: Date.now() - REFRESH_LOCK_LEASE_TTL_MS,
      }),
    );
    const service = createRefreshLockService({ locks: null, localStorageRef: storage, randomId: () => "tab-a" });

    await expect(service.runExclusive(async ({ acquiredAfterWait }) => acquiredAfterWait)).resolves.toBe(false);

    expect(storage.getItem(SERVICE_STORAGE_KEYS.REFRESH_LEASE_LOCK)).toBeNull();
  });

  it("ignores corrupt fallback lease values", async () => {
    const storage = createMemoryStorage();
    storage.setItem(SERVICE_STORAGE_KEYS.REFRESH_LEASE_LOCK, "{not-json");
    const service = createRefreshLockService({ locks: null, localStorageRef: storage, randomId: () => "tab-a" });

    await expect(service.runExclusive(async ({ acquired }) => acquired)).resolves.toBe(true);

    expect(storage.getItem(SERVICE_STORAGE_KEYS.REFRESH_LEASE_LOCK)).toBeNull();
  });

  it("runs without treating the fallback lease as a security boundary when storage fails", async () => {
    const localStorageRef = {
      getItem: vi.fn(() => {
        throw new Error("blocked");
      }),
      setItem: vi.fn(() => {
        throw new Error("blocked");
      }),
      removeItem: vi.fn(),
    };
    const service = createRefreshLockService({ locks: null, localStorageRef, randomId: () => "tab-a" });

    await expect(
      service.runExclusive(async ({ acquired, acquiredAfterWait }) => `${acquired}:${acquiredAfterWait}`),
    ).resolves.toBe("false:false");
  });
});
