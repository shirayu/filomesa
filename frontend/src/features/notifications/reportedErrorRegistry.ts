/**
 * Tracks error objects already surfaced as a notification via
 * useApiErrorHandler.handleError. GlobalErrorNotificationProvider's
 * unhandledrejection listener checks this registry so a caller that rethrows
 * after handleError (a common and legitimate pattern to also fail the awaited
 * call) does not produce a second, generic runtime-failure toast for the same
 * error. Uses a WeakSet so entries never need explicit cleanup.
 */
const reportedErrors = new WeakSet<WeakKey>();

export const markErrorReported = (error: unknown): void => {
  if (typeof error === "object" && error !== null) {
    reportedErrors.add(error);
  }
};

export const isErrorAlreadyReported = (error: unknown): boolean =>
  typeof error === "object" && error !== null && reportedErrors.has(error);
