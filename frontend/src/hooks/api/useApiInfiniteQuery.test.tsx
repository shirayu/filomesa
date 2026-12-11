import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { exponentialBackoffRetryDelay } from "@/lib/query-client";
import { useApiInfiniteQuery } from "./useApiInfiniteQuery";

const createWrapper = (queryClient: QueryClient) => {
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  );
};

describe("useApiInfiniteQuery", () => {
  it("preserves pagination and shares the API query retry contract", async () => {
    const queryClient = new QueryClient();
    const queryFn = vi
      .fn<(pageParam: string | undefined, signal: AbortSignal) => Promise<{ items: string[]; next?: string }>>()
      .mockResolvedValueOnce({ items: ["first"], next: "cursor-2" })
      .mockResolvedValueOnce({ items: ["second"] });

    const { result } = renderHook(
      () =>
        useApiInfiniteQuery({
          queryKey: ["api-infinite-query"],
          initialPageParam: "cursor-1",
          queryFn,
          getNextPageParam: (lastPage) => lastPage.next,
          failurePolicy: { kind: "silent" },
          authRecoveryPolicy: { mode: "authenticated-only" },
        }),
      { wrapper: createWrapper(queryClient) },
    );

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data?.pages).toEqual([{ items: ["first"], next: "cursor-2" }]);

    await act(async () => result.current.fetchNextPage());

    await waitFor(() =>
      expect(result.current.data?.pages).toEqual([{ items: ["first"], next: "cursor-2" }, { items: ["second"] }]),
    );
    expect(queryFn).toHaveBeenNthCalledWith(1, "cursor-1", expect.any(AbortSignal));
    expect(queryFn).toHaveBeenNthCalledWith(2, "cursor-2", expect.any(AbortSignal));
    const query = queryClient.getQueryCache().find({ queryKey: ["api-infinite-query"] });
    expect(query?.options.retryDelay).toBe(exponentialBackoffRetryDelay);
  });

  it("requires an explicit failure policy", () => {
    const queryFn = vi.fn().mockResolvedValue({ items: [] });
    // @ts-expect-error failurePolicy is required at the API infinite-query boundary
    const options: Parameters<typeof useApiInfiniteQuery>[0] = {
      queryKey: ["missing-policy"],
      initialPageParam: undefined,
      queryFn,
      getNextPageParam: () => undefined,
    };
    expect(options).toBeDefined();
  });
});
