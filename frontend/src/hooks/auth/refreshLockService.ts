import { v4 as uuidv4 } from "uuid";
import { SERVICE_STORAGE_KEYS } from "@/constants/cache";
import {
  type DurationMilliseconds,
  type RefreshLeaseHolderId,
  trustedDurationMilliseconds,
  trustedRefreshLeaseHolderId,
} from "@/types/semantic-types.gen";

const REFRESH_LOCK_NAME = "auth.refresh";
export const REFRESH_LOCK_LEASE_TTL_MS = trustedDurationMilliseconds(8_000);
export const REFRESH_LOCK_RENEWAL_MS = trustedDurationMilliseconds(2_000);
export const REFRESH_LOCK_WAIT_TIMEOUT_MS = trustedDurationMilliseconds(8_000);
export const REFRESH_LOCK_POLL_MS = trustedDurationMilliseconds(50);

interface RefreshLockRunContext {
  readonly acquired: boolean;
  readonly acquiredAfterWait: boolean;
}

type RefreshLockCallback<T> = (context: RefreshLockRunContext) => Promise<T>;

interface LockLike {
  readonly name: string;
}

interface LockManagerLike {
  request<T>(
    name: string,
    options: { ifAvailable: true },
    callback: (lock: LockLike | null) => T | Promise<T>,
  ): Promise<T>;
  request<T>(name: string, options: { signal: AbortSignal }, callback: (lock: LockLike) => T | Promise<T>): Promise<T>;
  request<T>(name: string, callback: (lock: LockLike) => T | Promise<T>): Promise<T>;
}

interface RefreshLease {
  readonly refreshLeaseHolderId: RefreshLeaseHolderId;
  readonly expiresAt: number;
  readonly updatedAt: number;
}

type LockAttempt<T> = { readonly acquired: true; readonly value: T } | { readonly acquired: false };

class LockCallbackError extends Error {
  constructor(readonly cause: unknown) {
    super("refresh lock callback failed");
  }
}

interface RefreshLockServiceOptions {
  readonly locks?: LockManagerLike | null;
  readonly localStorageRef?: Pick<Storage, "getItem" | "removeItem" | "setItem"> | null;
  readonly now?: () => number;
  readonly randomId?: () => string;
  readonly setTimeoutRef?: typeof setTimeout;
  readonly clearTimeoutRef?: typeof clearTimeout;
  readonly setIntervalRef?: typeof setInterval;
  readonly clearIntervalRef?: typeof clearInterval;
}

export interface RefreshLockService {
  runExclusive<T>(callback: RefreshLockCallback<T>): Promise<T>;
}

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

const parseLease = (value: string | null): RefreshLease | null => {
  if (value === null) {
    return null;
  }
  try {
    const parsed = JSON.parse(value);
    if (
      !isRecord(parsed) ||
      typeof parsed.refreshLeaseHolderId !== "string" ||
      parsed.refreshLeaseHolderId.length === 0 ||
      typeof parsed.expiresAt !== "number" ||
      !Number.isFinite(parsed.expiresAt) ||
      typeof parsed.updatedAt !== "number" ||
      !Number.isFinite(parsed.updatedAt)
    ) {
      return null;
    }
    return {
      refreshLeaseHolderId: trustedRefreshLeaseHolderId(parsed.refreshLeaseHolderId),
      expiresAt: parsed.expiresAt,
      updatedAt: parsed.updatedAt,
    };
  } catch {
    return null;
  }
};

const serializeLease = (lease: RefreshLease): string => JSON.stringify(lease);

const getDefaultLocks = (): LockManagerLike | null => {
  if (typeof navigator === "undefined" || !("locks" in navigator)) {
    return null;
  }
  return (navigator as Navigator & { locks?: LockManagerLike }).locks ?? null;
};

const getDefaultLocalStorage = (): Pick<Storage, "getItem" | "removeItem" | "setItem"> | null => {
  if (typeof localStorage === "undefined") {
    return null;
  }
  return localStorage;
};

const delay = (setTimeoutRef: typeof setTimeout, ms: DurationMilliseconds): Promise<void> =>
  new Promise((resolve) => {
    setTimeoutRef(resolve, ms);
  });

export const createRefreshLockService = (options: RefreshLockServiceOptions = {}): RefreshLockService => {
  const locks = options.locks === undefined ? getDefaultLocks() : options.locks;
  const localStorageRef = options.localStorageRef === undefined ? getDefaultLocalStorage() : options.localStorageRef;
  const now = options.now ?? (() => Date.now());
  const randomId = options.randomId ?? uuidv4;
  const setTimeoutRef = options.setTimeoutRef ?? setTimeout;
  const clearTimeoutRef = options.clearTimeoutRef ?? clearTimeout;
  const setIntervalRef = options.setIntervalRef ?? setInterval;
  const clearIntervalRef = options.clearIntervalRef ?? clearInterval;

  const withNavigatorLock = async <T>(callback: RefreshLockCallback<T>): Promise<T> => {
    let acquiredAfterWait = false;
    try {
      const immediateAttempt = await locks!.request(
        REFRESH_LOCK_NAME,
        { ifAvailable: true },
        async (lock): Promise<LockAttempt<T>> => {
          if (lock === null) {
            return { acquired: false };
          }
          try {
            return { acquired: true, value: await callback({ acquired: true, acquiredAfterWait: false }) };
          } catch (error) {
            throw new LockCallbackError(error);
          }
        },
      );
      if (immediateAttempt.acquired) {
        return immediateAttempt.value;
      }
      acquiredAfterWait = true;
      const waitTimeoutController = new AbortController();
      const waitTimeoutId = setTimeoutRef(() => {
        waitTimeoutController.abort();
      }, REFRESH_LOCK_WAIT_TIMEOUT_MS);
      try {
        return await locks!.request(REFRESH_LOCK_NAME, { signal: waitTimeoutController.signal }, async () => {
          try {
            return await callback({ acquired: true, acquiredAfterWait: true });
          } catch (error) {
            throw new LockCallbackError(error);
          }
        });
      } finally {
        clearTimeoutRef(waitTimeoutId);
      }
    } catch (error) {
      if (error instanceof LockCallbackError) {
        throw error.cause;
      }
      return await callback({ acquired: false, acquiredAfterWait });
    }
  };

  const readLease = (): RefreshLease | null => {
    try {
      return parseLease(localStorageRef?.getItem(SERVICE_STORAGE_KEYS.REFRESH_LEASE_LOCK) ?? null);
    } catch {
      return null;
    }
  };

  const writeLease = (lease: RefreshLease): boolean => {
    try {
      localStorageRef?.setItem(SERVICE_STORAGE_KEYS.REFRESH_LEASE_LOCK, serializeLease(lease));
      return readLease()?.refreshLeaseHolderId === lease.refreshLeaseHolderId;
    } catch {
      return false;
    }
  };

  const tryAcquireLease = (refreshLeaseHolderId: RefreshLeaseHolderId): boolean => {
    const currentLease = readLease();
    if (
      currentLease !== null &&
      currentLease.expiresAt > now() &&
      currentLease.refreshLeaseHolderId !== refreshLeaseHolderId
    ) {
      return false;
    }
    return writeLease({
      refreshLeaseHolderId,
      expiresAt: now() + REFRESH_LOCK_LEASE_TTL_MS,
      updatedAt: now(),
    });
  };

  const releaseLease = (refreshLeaseHolderId: RefreshLeaseHolderId): void => {
    try {
      if (readLease()?.refreshLeaseHolderId === refreshLeaseHolderId) {
        localStorageRef?.removeItem(SERVICE_STORAGE_KEYS.REFRESH_LEASE_LOCK);
      }
    } catch {
      return;
    }
  };

  const renewLease = (refreshLeaseHolderId: RefreshLeaseHolderId): void => {
    const currentLease = readLease();
    if (currentLease?.refreshLeaseHolderId !== refreshLeaseHolderId) {
      return;
    }
    writeLease({
      refreshLeaseHolderId,
      expiresAt: now() + REFRESH_LOCK_LEASE_TTL_MS,
      updatedAt: now(),
    });
  };

  const withLeaseLock = async <T>(callback: RefreshLockCallback<T>): Promise<T> => {
    if (localStorageRef === null) {
      return await callback({ acquired: false, acquiredAfterWait: false });
    }

    const refreshLeaseHolderId = trustedRefreshLeaseHolderId(randomId());
    let acquiredAfterWait = false;
    if (!tryAcquireLease(refreshLeaseHolderId)) {
      if (readLease() === null) {
        return await callback({ acquired: false, acquiredAfterWait: false });
      }
      acquiredAfterWait = true;
      const deadline = now() + REFRESH_LOCK_WAIT_TIMEOUT_MS;
      while (now() < deadline && !tryAcquireLease(refreshLeaseHolderId)) {
        await delay(setTimeoutRef, REFRESH_LOCK_POLL_MS);
      }
    }

    if (readLease()?.refreshLeaseHolderId !== refreshLeaseHolderId) {
      return await callback({ acquired: false, acquiredAfterWait });
    }

    const renewalId = setIntervalRef(() => {
      renewLease(refreshLeaseHolderId);
    }, REFRESH_LOCK_RENEWAL_MS);
    try {
      return await callback({ acquired: true, acquiredAfterWait });
    } finally {
      clearIntervalRef(renewalId);
      releaseLease(refreshLeaseHolderId);
    }
  };

  return {
    async runExclusive<T>(callback: RefreshLockCallback<T>): Promise<T> {
      if (locks !== null) {
        return await withNavigatorLock(callback);
      }
      return await withLeaseLock(callback);
    },
  };
};

export const refreshLockService = createRefreshLockService();
