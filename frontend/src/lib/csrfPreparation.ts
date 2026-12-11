import type { DurationMilliseconds } from "@/types/semantic-types.gen";
import type { CookieValue } from "./cookies";

/** Thrown when GET /auth/csrf succeeded but the browser did not store the CSRF cookie. */
export class CsrfCookieNotStoredError extends Error {
  constructor() {
    super("CSRF cookie was not stored by the browser after GET /auth/csrf");
    this.name = "CsrfCookieNotStoredError";
  }
}

/** The subset of the Web Locks API used here; navigator.locks satisfies it. */
/** Thrown when the CSRF cookie disappeared after preparation; no GET was observed to fail, so it is not a "not stored" failure. */
export class CsrfCookieLostError extends Error {
  constructor() {
    super("CSRF cookie disappeared before the request was sent");
    this.name = "CsrfCookieLostError";
  }
}

export interface CsrfLocks {
  request<T>(name: string, options: { readonly signal: AbortSignal }, callback: () => Promise<T>): Promise<T>;
}

export interface CsrfPreparationOptions {
  readonly readCookie: () => CookieValue | null;
  readonly fetchCsrf: (signal: AbortSignal) => Promise<unknown>;
  /** Total budget for lock acquisition, the GET, and the cookie re-check. */
  readonly timeoutMs: DurationMilliseconds;
  readonly lockName: string;
  /** Cross-tab lock manager. Without it, preparation is only deduplicated within the page. */
  readonly locks?: CsrfLocks | undefined;
}

export interface CsrfPreparation {
  /** Resolves once the CSRF cookie is present. Does not retry; the caller's signal only stops its own wait. */
  readonly ensure: (options?: { readonly signal?: AbortSignal | undefined }) => Promise<void>;
}

const abortError = (signal: AbortSignal): unknown =>
  signal.reason ?? new DOMException("The operation was aborted.", "AbortError");

const waitWithSignal = <T>(promise: Promise<T>, signal: AbortSignal | undefined): Promise<T> => {
  if (!signal) {
    return promise;
  }
  if (signal.aborted) {
    return Promise.reject(abortError(signal));
  }
  return new Promise<T>((resolve, reject) => {
    const onAbort = () => {
      reject(abortError(signal));
    };
    signal.addEventListener("abort", onAbort, { once: true });
    promise.then(
      (value) => {
        signal.removeEventListener("abort", onAbort);
        resolve(value);
      },
      (error: unknown) => {
        signal.removeEventListener("abort", onAbort);
        reject(error);
      },
    );
  });
};

export const createCsrfPreparation = (options: CsrfPreparationOptions): CsrfPreparation => {
  let inFlight: Promise<void> | null = null;

  const prepareIfMissing = async (signal: AbortSignal): Promise<void> => {
    if (options.readCookie()) {
      return;
    }
    await options.fetchCsrf(signal);
    // A 2xx response does not prove the browser stored the cookie (e.g. a Secure cookie left over
    // from an HTTPS origin on the same host rejects the HTTP Set-Cookie).
    if (!options.readCookie()) {
      throw new CsrfCookieNotStoredError();
    }
  };

  const startShared = (): Promise<void> => {
    const controller = new AbortController();
    const timer = setTimeout(() => {
      // Default reason is an AbortError, which login error classification maps to a timeout.
      controller.abort();
    }, options.timeoutMs);
    const run = options.locks
      ? options.locks.request(options.lockName, { signal: controller.signal }, () =>
          prepareIfMissing(controller.signal),
        )
      : prepareIfMissing(controller.signal);
    const shared = Promise.resolve(run).finally(() => {
      clearTimeout(timer);
      inFlight = null;
    });
    // Waiters observe the rejection; this keeps an all-waiters-aborted failure from being unhandled.
    shared.catch(() => undefined);
    return shared;
  };

  return {
    ensure: (callOptions = {}) => {
      const { signal } = callOptions;
      if (signal?.aborted) {
        return Promise.reject(abortError(signal));
      }
      if (options.readCookie()) {
        return Promise.resolve();
      }
      inFlight ??= startShared();
      return waitWithSignal(inFlight, signal);
    },
  };
};
