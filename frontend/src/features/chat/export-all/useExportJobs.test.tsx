import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import { type ReactNode, useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { parseUserId } from "@/types/semantic-types.gen";
import { useExportJobs } from "./useExportJobs";

const { mockUseApiQuery, mockUseApiMutation, mockListExportJobs, mockUser } = vi.hoisted(() => ({
  mockUseApiQuery: vi.fn(),
  mockUseApiMutation: vi.fn(),
  mockListExportJobs: vi.fn(),
  mockUser: (() => {
    let current: { id: ReturnType<typeof parseUserId> } | null = null;
    return {
      get current() {
        return current;
      },
      set current(value: { id: ReturnType<typeof parseUserId> } | null) {
        current = value;
      },
    };
  })(),
}));

vi.mock("@/hooks/api/useApiQuery", () => ({ useApiQuery: mockUseApiQuery }));
vi.mock("@/hooks/api/useApiMutation", () => ({ useApiMutation: mockUseApiMutation }));
vi.mock("@/hooks/auth/useAuth", () => ({ useOptionalAuth: () => ({ user: mockUser.current }) }));
vi.mock("./exportAllSessionsService", () => ({
  cancelExportAllSessionsJob: vi.fn(),
  createExportAllSessionsJob: vi.fn(),
  deleteExportAllSessionsJob: vi.fn(),
  downloadExportAllSessionsJobWithFilename: vi.fn(),
  listExportAllSessionsJobs: mockListExportJobs,
}));
vi.mock("@/lib/downloadFile", () => ({ downloadBlob: vi.fn() }));

const wrapper = ({ children }: { children: ReactNode }) => (
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    {children}
  </QueryClientProvider>
);

describe("useExportJobs", () => {
  it("scopes the list cache to the authenticated user and polls active rows only", () => {
    mockUser.current = { id: parseUserId("00000000-0000-4000-8000-000000000001") };
    mockUseApiQuery.mockImplementation((options) => {
      expect(options.queryKey).toEqual(["exports", "00000000-0000-4000-8000-000000000001", 0]);
      expect(options.refetchInterval({ state: { data: { items: [{ status: "running" }] } } })).toBe(2000);
      expect(options.refetchInterval({ state: { data: { items: [{ status: "done" }] } } })).toBe(false);
      return {
        data: { items: [], next_offset: null, total_count: 0 },
        isLoading: false,
        isFetching: false,
        error: null,
        refetch: vi.fn(),
      };
    });
    mockUseApiMutation.mockReturnValue({ mutateAsync: vi.fn(), isPending: false, variables: undefined });

    const { result } = renderHook(() => useExportJobs(), { wrapper });

    expect(result.current.jobs).toEqual([]);
  });

  it("requests and exposes the next page from the independent list response fixture", async () => {
    const userId = parseUserId("00000000-0000-4000-8000-000000000001");
    const firstPage = {
      items: [
        {
          job_id: "00000000-0000-4000-8000-000000000101",
          status: "done",
          created_at: "2026-09-23T00:00:00Z",
          completed_at: "2026-09-23T00:01:00Z",
          expires_at: new Date(Date.now() + 30 * 24 * 60 * 60 * 1000).toISOString(),
          error: null,
        },
      ],
      next_offset: 20,
      total_count: 21,
    };
    const secondPage = {
      items: [
        {
          job_id: "00000000-0000-4000-8000-000000000121",
          status: "done",
          created_at: "2026-09-22T00:00:00Z",
          completed_at: "2026-09-22T00:01:00Z",
          expires_at: new Date(Date.now() + 30 * 24 * 60 * 60 * 1000).toISOString(),
          error: null,
        },
      ],
      next_offset: null,
      total_count: 21,
    };
    const optionsByOffset = new Map<number, { queryFn: (signal: AbortSignal) => Promise<unknown> }>();
    mockUser.current = { id: userId };
    mockListExportJobs.mockResolvedValue(secondPage);
    mockUseApiQuery.mockImplementation((options) => {
      const offset = options.queryKey[2];
      optionsByOffset.set(offset, options);
      return {
        data: offset === 0 ? firstPage : secondPage,
        isLoading: false,
        isFetching: false,
        error: null,
        refetch: vi.fn(),
      };
    });
    mockUseApiMutation.mockReturnValue({ mutateAsync: vi.fn(), isPending: false, variables: undefined });

    const { result } = renderHook(() => useExportJobs(), { wrapper });
    expect(result.current.jobs).toEqual(firstPage.items);
    expect(result.current.totalPages).toBe(2);

    result.current.onPageChange(1);

    await waitFor(() => {
      expect(result.current.page).toBe(1);
      expect(result.current.jobs).toEqual(secondPage.items);
      expect(optionsByOffset.has(20)).toBe(true);
    });
    const controller = new AbortController();
    await expect(optionsByOffset.get(20)?.queryFn(controller.signal)).resolves.toEqual(secondPage);
    expect(mockListExportJobs).toHaveBeenCalledWith(20, 20, controller.signal);
  });

  it("removes the previous user's export cache when the authenticated user changes", async () => {
    mockUseApiQuery.mockReturnValue({
      data: { items: [], next_offset: null, total_count: 0 },
      isLoading: false,
      isFetching: false,
      error: null,
      refetch: vi.fn(),
    });
    mockUseApiMutation.mockReturnValue({ mutateAsync: vi.fn(), isPending: false, variables: undefined });

    const queryClient = new QueryClient();
    // biome-ignore lint/correctness/noComponentHookFactories: This component is scoped to one test fixture.
    const TestWrapper = ({ children }: { children: ReactNode }) => {
      const [client] = useState(queryClient);
      return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
    };
    const userA = parseUserId("00000000-0000-4000-8000-000000000001");
    const userB = parseUserId("00000000-0000-4000-8000-000000000002");
    mockUser.current = { id: userA };
    queryClient.setQueryData(CACHE_KEYS.EXPORT_JOBS(userA), { items: [], next_offset: null, total_count: 0 });
    const { rerender } = renderHook(() => useExportJobs(), { wrapper: TestWrapper });

    mockUser.current = { id: userB };
    rerender();

    await waitFor(() => expect(queryClient.getQueryData(CACHE_KEYS.EXPORT_JOBS(userA))).toBeUndefined());
  });
});
