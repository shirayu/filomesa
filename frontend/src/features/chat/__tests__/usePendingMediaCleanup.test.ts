/**
 * Unit tests for usePendingMediaCleanup implementation.
 * Tests the real deletePendingKeysAsync and flushPendingDeleteKeys logic
 * without mocking the module itself (unlike pending-cleanup.test.tsx which mocks it).
 */
import { renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { usePendingMediaCleanup } from "@/features/chat/hooks/usePendingMediaCleanup";
import { buildCookieValue, buildMediaAssetId } from "@/test/utils/semantic-type-builders";
import {
  AUTH_CSRF_HEADER_NAME,
  MAX_PENDING_DELETE_KEYS,
  MEDIA_PENDING_DELETE_ENDPOINT,
} from "@/types/api/contracts.gen";
import { deletePendingMediaApiMediaPendingDeletionsPost } from "@/types/api/sdk.gen";
import { zMediaPendingDeleteRequest } from "@/types/api/zod.gen";

vi.mock("@/types/api/sdk.gen", () => ({
  deletePendingMediaApiMediaPendingDeletionsPost: vi.fn().mockResolvedValue({}),
}));

vi.mock("@/lib/api-client", () => ({
  apiClient: {},
}));

vi.mock("@/lib/cookies", () => ({
  cookieName: vi.fn((name: string) => name),
  readCsrfCookieValue: vi.fn().mockReturnValue(null),
}));

// Import after mocks are set up so we can control readCsrfCookieValue per-test
import { readCsrfCookieValue } from "@/lib/cookies";

const KEYS = [
  buildMediaAssetId("11111111-1111-4111-8111-111111111111"),
  buildMediaAssetId("22222222-2222-4222-8222-222222222222"),
];
const mediaAssetIdAt = (index: number) =>
  buildMediaAssetId(`11111111-1111-4111-8111-${String(index).padStart(12, "0")}`);

describe("usePendingMediaCleanup — deletePendingKeys", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("calls deletePendingMediaApiMediaPendingDeletionsPost with the given keys", async () => {
    const { result } = renderHook(() => usePendingMediaCleanup());
    await result.current.deletePendingKeys(KEYS);

    expect(deletePendingMediaApiMediaPendingDeletionsPost).toHaveBeenCalledTimes(1);
    expect(deletePendingMediaApiMediaPendingDeletionsPost).toHaveBeenCalledWith(
      expect.objectContaining({ body: { media_asset_ids: KEYS } }),
    );
  });

  it("does not call the API when keys is empty", async () => {
    const { result } = renderHook(() => usePendingMediaCleanup());
    await result.current.deletePendingKeys([]);

    expect(deletePendingMediaApiMediaPendingDeletionsPost).not.toHaveBeenCalled();
  });

  it("deduplicates keys and sends at most the generated key limit per request", async () => {
    const uniqueKeys = Array.from({ length: MAX_PENDING_DELETE_KEYS * 2 + 1 }, (_, i) => mediaAssetIdAt(i));
    const { result } = renderHook(() => usePendingMediaCleanup());
    await result.current.deletePendingKeys([...uniqueKeys, mediaAssetIdAt(0), mediaAssetIdAt(MAX_PENDING_DELETE_KEYS)]);

    expect(deletePendingMediaApiMediaPendingDeletionsPost).toHaveBeenCalledTimes(3);
    const requestKeys = vi
      .mocked(deletePendingMediaApiMediaPendingDeletionsPost)
      .mock.calls.map(([request]) => request.body?.media_asset_ids);
    expect(requestKeys).toEqual([
      uniqueKeys.slice(0, MAX_PENDING_DELETE_KEYS),
      uniqueKeys.slice(MAX_PENDING_DELETE_KEYS, MAX_PENDING_DELETE_KEYS * 2),
      uniqueKeys.slice(MAX_PENDING_DELETE_KEYS * 2),
    ]);
    expect(requestKeys.every((keys) => keys !== undefined && keys.length <= MAX_PENDING_DELETE_KEYS)).toBe(true);
  });

  it("resolves without throwing even when the API rejects", async () => {
    vi.mocked(deletePendingMediaApiMediaPendingDeletionsPost).mockRejectedValueOnce(new Error("network error"));

    const { result } = renderHook(() => usePendingMediaCleanup());
    await expect(result.current.deletePendingKeys(KEYS)).resolves.toBeUndefined();
  });

  it("continues deleting later chunks when an API request rejects", async () => {
    vi.mocked(deletePendingMediaApiMediaPendingDeletionsPost).mockRejectedValueOnce(new Error("network error"));
    const keys = Array.from({ length: 101 }, (_, i) => mediaAssetIdAt(i));

    const { result } = renderHook(() => usePendingMediaCleanup());
    await expect(result.current.deletePendingKeys(keys)).resolves.toBeUndefined();

    expect(deletePendingMediaApiMediaPendingDeletionsPost).toHaveBeenCalledTimes(2);
  });
});

describe("usePendingMediaCleanup — flushPendingDeleteKeys", () => {
  const mockFetch = vi.fn<typeof fetch>().mockResolvedValue(new Response());

  beforeEach(() => {
    vi.clearAllMocks();
    vi.stubGlobal("fetch", mockFetch);
    vi.mocked(readCsrfCookieValue).mockReturnValue(null);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("does not call fetch when keys is empty", () => {
    const { result } = renderHook(() => usePendingMediaCleanup());
    result.current.flushPendingDeleteKeys([]);

    expect(mockFetch).not.toHaveBeenCalled();
  });

  it("does not call fetch when CSRF token is absent", () => {
    const { result } = renderHook(() => usePendingMediaCleanup());
    result.current.flushPendingDeleteKeys(KEYS);

    expect(mockFetch).not.toHaveBeenCalled();
  });

  it("sends keepalive fetch with CSRF header and a generated-schema-valid body", () => {
    vi.mocked(readCsrfCookieValue).mockReturnValue(buildCookieValue("csrf-token-abc"));

    const { result } = renderHook(() => usePendingMediaCleanup());
    result.current.flushPendingDeleteKeys(KEYS);

    expect(mockFetch).toHaveBeenCalledTimes(1);
    const [url, init] = mockFetch.mock.calls[0] ?? [];
    if (!init) throw new Error("fetch request init is missing");
    expect(url).toContain(MEDIA_PENDING_DELETE_ENDPOINT);
    expect(init.keepalive).toBe(true);
    expect(init.credentials).toBe("include");
    expect(new Headers(init.headers).get(AUTH_CSRF_HEADER_NAME)).toBe("csrf-token-abc");
    if (typeof init.body !== "string") throw new Error("fetch request body is missing");
    expect(zMediaPendingDeleteRequest.parse(JSON.parse(init.body))).toEqual({
      media_asset_ids: KEYS,
    });
  });

  it("chunks all keys at the generated pending delete limit without dropping later keys", () => {
    vi.mocked(readCsrfCookieValue).mockReturnValue(buildCookieValue("csrf-token-abc"));
    const manyKeys = Array.from({ length: MAX_PENDING_DELETE_KEYS + 1 }, (_, i) => mediaAssetIdAt(i + 1));

    const { result } = renderHook(() => usePendingMediaCleanup());
    result.current.flushPendingDeleteKeys(manyKeys);

    expect(mockFetch).toHaveBeenCalledTimes(2);
    const requestBodies = mockFetch.mock.calls.map(([, init]) => {
      if (!init || typeof init.body !== "string") throw new Error("fetch request body is missing");
      return zMediaPendingDeleteRequest.parse(JSON.parse(init.body));
    });
    expect(requestBodies[0]?.media_asset_ids).toHaveLength(MAX_PENDING_DELETE_KEYS);
    expect(requestBodies[1]?.media_asset_ids).toEqual([manyKeys[MAX_PENDING_DELETE_KEYS]]);
  });
});
