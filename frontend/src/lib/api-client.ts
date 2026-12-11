import { createClient, createConfig } from "@/types/api/client";
import {
  AUTH_CSRF_HEADER_NAME,
  RUNTIME_CONTRACT_VERSION,
  RUNTIME_CONTRACT_VERSION_HEADER,
} from "@/types/api/contracts.gen";
import { getCsrfTokenAuthCsrfGet } from "@/types/api/sdk.gen";
import { trustedDurationMilliseconds } from "@/types/semantic-types.gen";
import { getApiBaseUrl } from "./apiBaseUrl";
import { readCsrfCookieValue, rememberCsrfCookieName } from "./cookies";
import { CsrfCookieLostError, createCsrfPreparation } from "./csrfPreparation";

const UNSAFE_METHODS = new Set(["DELETE", "PATCH", "POST", "PUT"]);

// Configure auto-generated client
export const apiClient = createClient(
  createConfig({
    baseUrl: getApiBaseUrl(),
    throwOnError: true,
    credentials: "include",
  }),
);

const CSRF_PREPARATION_TIMEOUT_MS = trustedDurationMilliseconds(8_000);
const CSRF_LOCK_NAME = "auth.csrf";

/**
 * Single owner of "the CSRF cookie exists before an unsafe request is sent".
 * Concurrent callers share one GET /auth/csrf (page-level single flight plus a cross-tab Web Lock).
 * The unload-time keepalive fetch in usePendingMediaCleanup bypasses this interceptor by design: it cannot wait.
 */
export const csrfPreparation = createCsrfPreparation({
  readCookie: readCsrfCookieValue,
  fetchCsrf: async (signal) => {
    const { data } = await getCsrfTokenAuthCsrfGet({ client: apiClient, signal, throwOnError: true });
    rememberCsrfCookieName(data.cookie_name);
  },
  timeoutMs: CSRF_PREPARATION_TIMEOUT_MS,
  lockName: CSRF_LOCK_NAME,
  locks: typeof navigator !== "undefined" && "locks" in navigator ? navigator.locks : undefined,
});

apiClient.interceptors.request.use(async (request) => {
  const versionedHeaders = new Headers(request.headers);
  versionedHeaders.set(RUNTIME_CONTRACT_VERSION_HEADER, String(RUNTIME_CONTRACT_VERSION));
  const versionedRequest = new Request(request, { headers: versionedHeaders });
  if (!UNSAFE_METHODS.has(request.method.toUpperCase())) {
    return versionedRequest;
  }

  await csrfPreparation.ensure({ signal: request.signal });
  const csrfToken = readCsrfCookieValue();
  if (!csrfToken) {
    // The cookie vanished between preparation and sending: never send a protected write without it.
    throw new CsrfCookieLostError();
  }
  // lint: closed-contract-boundary-exempt - DOM Headers API only accepts raw string keys/values
  if (versionedRequest.headers.has(AUTH_CSRF_HEADER_NAME)) {
    return versionedRequest;
  }

  const headers = new Headers(versionedRequest.headers);
  // lint: closed-contract-boundary-exempt - DOM Headers API only accepts raw string keys/values
  headers.set(AUTH_CSRF_HEADER_NAME, csrfToken);
  return new Request(versionedRequest, { headers });
});

apiClient.interceptors.error.use((error, response) => {
  if (response && error !== null && typeof error === "object" && !Array.isArray(error) && !("status" in error)) {
    return { ...error, status: response.status };
  }

  return error;
});
