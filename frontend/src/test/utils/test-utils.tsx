import {
  QueryClient,
  QueryClientProvider,
  type QueryObserverLoadingErrorResult,
  type QueryObserverLoadingResult,
  type QueryObserverSuccessResult,
  type UseMutationResult,
} from "@tanstack/react-query";
import { type RenderOptions, render } from "@testing-library/react";
import type { ReactElement } from "react";
import { I18nextProvider } from "react-i18next";
import { MemoryRouter } from "react-router";
import { vi } from "vitest";
import { GlobalSearchContext } from "@/hooks/globalSearchContext";
import i18n from "@/lib/i18n";

export const createMockQuerySuccess = <TData, TError = Error>(
  data: TData,
  overrides: Partial<QueryObserverSuccessResult<TData, TError>> = {},
): QueryObserverSuccessResult<TData, TError> => ({
  data,
  dataUpdatedAt: 0,
  error: null,
  errorUpdatedAt: 0,
  failureCount: 0,
  failureReason: null,
  errorUpdateCount: 0,
  isError: false,
  isFetched: true,
  isFetchedAfterMount: true,
  isFetching: false,
  isLoading: false,
  isPending: false,
  isLoadingError: false,
  isInitialLoading: false,
  isPaused: false,
  isPlaceholderData: false,
  isRefetchError: false,
  isRefetching: false,
  isStale: false,
  isSuccess: true,
  isEnabled: true,
  refetch: vi.fn(),
  status: "success",
  fetchStatus: "idle",
  ...overrides,
});

export const createMockQueryLoading = <TData, TError = Error>(): QueryObserverLoadingResult<TData, TError> => ({
  data: undefined,
  dataUpdatedAt: 0,
  error: null,
  errorUpdatedAt: 0,
  failureCount: 0,
  failureReason: null,
  errorUpdateCount: 0,
  isError: false,
  isFetched: false,
  isFetchedAfterMount: false,
  isFetching: true,
  isLoading: true,
  isPending: true,
  isLoadingError: false,
  isInitialLoading: true,
  isPaused: false,
  isPlaceholderData: false,
  isRefetchError: false,
  isRefetching: false,
  isStale: true,
  isSuccess: false,
  isEnabled: true,
  refetch: vi.fn(),
  status: "pending",
  fetchStatus: "fetching",
});

export const createMockQueryError = <TData, TError = Error>(
  error: TError,
): QueryObserverLoadingErrorResult<TData, TError> => ({
  data: undefined,
  dataUpdatedAt: 0,
  error,
  errorUpdatedAt: 0,
  failureCount: 1,
  failureReason: error,
  errorUpdateCount: 1,
  isError: true,
  isFetched: true,
  isFetchedAfterMount: true,
  isFetching: false,
  isLoading: false,
  isPending: false,
  isLoadingError: true,
  isInitialLoading: false,
  isPaused: false,
  isPlaceholderData: false,
  isRefetchError: false,
  isRefetching: false,
  isStale: true,
  isSuccess: false,
  isEnabled: true,
  refetch: vi.fn(),
  status: "error",
  fetchStatus: "idle",
});

export const createMockMutationResult = <TData = unknown, TError = Error, TVariables = unknown>(
  overrides: Partial<UseMutationResult<TData, TError, TVariables>> = {},
): UseMutationResult<TData, TError, TVariables> => {
  const result: UseMutationResult<TData, TError, TVariables> = {
    context: undefined,
    data: undefined,
    error: null,
    failureCount: 0,
    failureReason: null,
    isPaused: false,
    status: "idle",
    variables: undefined,
    submittedAt: 0,
    isError: false,
    isIdle: true,
    isPending: false,
    isSuccess: false,
    mutate: vi.fn<UseMutationResult<TData, TError, TVariables>["mutate"]>(),
    mutateAsync: vi.fn<UseMutationResult<TData, TError, TVariables>["mutateAsync"]>(),
    reset: vi.fn(),
  };
  return Object.assign(result, overrides);
};

export const createTestConfigCapture = <T,>() => {
  let captured: T | undefined;

  return {
    capture: (config: T): T => {
      captured = config;
      return config;
    },
    get: (): T => {
      if (captured === undefined) {
        throw new Error("Expected a test config to be captured");
      }
      return captured;
    },
  };
};

/**
 * Custom render function for testing
 * Renders components wrapped with necessary providers
 */
const AllTheProviders = ({ children }: { children: React.ReactNode }) => {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  });

  return (
    <I18nextProvider i18n={i18n}>
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <GlobalSearchContext.Provider value={{ openSearch: () => undefined, closeSearch: () => undefined }}>
            {children}
          </GlobalSearchContext.Provider>
        </MemoryRouter>
      </QueryClientProvider>
    </I18nextProvider>
  );
};

const customRender = (ui: ReactElement, options?: Omit<RenderOptions, "wrapper">) =>
  render(ui, { wrapper: AllTheProviders, ...options });

// re-export everything
export * from "@testing-library/react";

// override render method
export { customRender as render };
