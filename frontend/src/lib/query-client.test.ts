import { describe, expect, it } from "vitest";
import { CACHE_CONFIG, DEFAULT_QUERY_CACHE_CONFIG } from "@/constants/cache";
import { createQueryClient, exponentialBackoffRetryDelay } from "./query-client";

const requireRetryFunction = (value: unknown): ((count: number, error: unknown) => boolean) => {
  if (typeof value !== "function") {
    throw new Error("Expected a retry function");
  }
  return (count, error) => Boolean(Reflect.apply(value, undefined, [count, error]));
};

describe("createQueryClient", () => {
  it("returns a QueryClient instance", () => {
    const client = createQueryClient();
    expect(client).toBeDefined();
    expect(typeof client.getQueryData).toBe("function");
  });

  describe("query retry", () => {
    it("does not retry 4xx errors", () => {
      const client = createQueryClient();
      const retryFn = requireRetryFunction(client.getDefaultOptions().queries?.retry);
      expect(retryFn(0, { status: 400 })).toBe(false);
      expect(retryFn(0, { status: 401 })).toBe(false);
      expect(retryFn(0, { status: 403 })).toBe(false);
      expect(retryFn(0, { status: 404 })).toBe(false);
      expect(retryFn(0, { status: 499 })).toBe(false);
    });

    it("retries non-4xx errors up to 3 times", () => {
      const client = createQueryClient();
      const retryFn = requireRetryFunction(client.getDefaultOptions().queries?.retry);
      expect(retryFn(0, { status: 500 })).toBe(true);
      expect(retryFn(1, { status: 500 })).toBe(true);
      expect(retryFn(2, { status: 500 })).toBe(true);
      expect(retryFn(3, { status: 500 })).toBe(false);
    });

    it("retries network errors (no status) up to 3 times", () => {
      const client = createQueryClient();
      const retryFn = requireRetryFunction(client.getDefaultOptions().queries?.retry);
      expect(retryFn(0, new Error("network error"))).toBe(true);
      expect(retryFn(2, new Error("network error"))).toBe(true);
      expect(retryFn(3, new Error("network error"))).toBe(false);
    });

    it("retries null error up to 3 times", () => {
      const client = createQueryClient();
      const retryFn = requireRetryFunction(client.getDefaultOptions().queries?.retry);
      expect(retryFn(0, null)).toBe(true);
      expect(retryFn(3, null)).toBe(false);
    });
  });

  describe("mutation retry", () => {
    it("does not retry 4xx errors", () => {
      const client = createQueryClient();
      const retryFn = requireRetryFunction(client.getDefaultOptions().mutations?.retry);
      expect(retryFn(0, { status: 400 })).toBe(false);
      expect(retryFn(0, { status: 422 })).toBe(false);
    });

    it("retries 5xx errors up to 3 times", () => {
      const client = createQueryClient();
      const retryFn = requireRetryFunction(client.getDefaultOptions().mutations?.retry);
      expect(retryFn(0, { status: 503 })).toBe(true);
      expect(retryFn(2, { status: 503 })).toBe(true);
      expect(retryFn(3, { status: 503 })).toBe(false);
    });
  });

  describe("cache settings", () => {
    it("has correct default staleTime and gcTime", () => {
      const client = createQueryClient();
      expect(client.getDefaultOptions().queries?.staleTime).toBe(5000);
      expect(client.getDefaultOptions().queries?.gcTime).toBe(60000);
    });

    it("disables refetchOnWindowFocus", () => {
      const client = createQueryClient();
      expect(client.getDefaultOptions().queries?.refetchOnWindowFocus).toBe(false);
    });

    it("enables refetchOnReconnect always", () => {
      const client = createQueryClient();
      expect(client.getDefaultOptions().queries?.refetchOnReconnect).toBe("always");
    });
  });
});

describe("exponentialBackoffRetryDelay", () => {
  it("doubles the delay per attempt from a 1 second base", () => {
    expect(exponentialBackoffRetryDelay(0)).toBe(1000);
    expect(exponentialBackoffRetryDelay(1)).toBe(2000);
    expect(exponentialBackoffRetryDelay(2)).toBe(4000);
    expect(exponentialBackoffRetryDelay(3)).toBe(8000);
  });

  it("caps the delay at 30 seconds", () => {
    expect(exponentialBackoffRetryDelay(5)).toBe(30000);
    expect(exponentialBackoffRetryDelay(10)).toBe(30000);
  });

  it("is wired as the default query and mutation retryDelay", () => {
    const client = createQueryClient();
    expect(client.getDefaultOptions().queries?.retryDelay).toBe(exponentialBackoffRetryDelay);
    expect(client.getDefaultOptions().mutations?.retryDelay).toBe(exponentialBackoffRetryDelay);
  });
});

describe("CACHE_CONFIG", () => {
  it("preserves the global query cache defaults", () => {
    expect(DEFAULT_QUERY_CACHE_CONFIG).toEqual({ staleTime: 5000, gcTime: 60000 });
  });

  it("preserves the cache lifetimes for each endpoint group", () => {
    expect(CACHE_CONFIG).toEqual({
      AUTH: { staleTime: 300000, gcTime: 1800000 },
      CHAT: { staleTime: 1000, gcTime: 10000 },
      CONFIG: { staleTime: 30000, gcTime: 120000 },
      MODELS: { staleTime: 5000, gcTime: 60000 },
      USER_SETTINGS: { staleTime: 5000, gcTime: 60000 },
      API_KEYS: { staleTime: 300000, gcTime: 1800000 },
      AUTH_SESSIONS: { staleTime: 5000, gcTime: 60000 },
    });
  });
});
