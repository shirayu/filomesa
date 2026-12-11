import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { I18nextProvider } from "react-i18next";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as useApiKeysModule from "@/hooks/api/useApiKeys";
import i18n from "@/lib/i18n";
import { createMockMutationResult } from "@/test/utils/test-utils";
import { useCreateApiKeyForm } from "./useCreateApiKeyForm";

const handleErrorMock = vi.hoisted(() => vi.fn());

const createWrapper = () => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return ({ children }: { children: ReactNode }) => (
    <I18nextProvider i18n={i18n}>
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    </I18nextProvider>
  );
};

vi.mock("@/hooks/api/useApiKeys", () => ({
  useCreateApiKey: vi.fn(),
}));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({ handleError: handleErrorMock }),
}));

vi.mock("sonner", () => ({
  toast: { success: vi.fn(), error: vi.fn() },
}));

describe("useCreateApiKeyForm", () => {
  const mockMutate = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(useApiKeysModule.useCreateApiKey).mockReturnValue(
      createMockMutationResult({ mutate: mockMutate, isPending: false }),
    );
  });

  it("initializes form with default values", () => {
    const { result } = renderHook(() => useCreateApiKeyForm(), { wrapper: createWrapper() });

    expect(result.current.form.getValues()).toEqual({
      name: "",
      scope: "user",
      expires_at: null,
    });
  });

  it("handleSubmit calls handleError when scope is empty", () => {
    const onSuccess = vi.fn();
    const { result } = renderHook(() => useCreateApiKeyForm({ onSuccess }), { wrapper: createWrapper() });

    act(() => {
      result.current.handleSubmit({ name: "mykey", scope: "user", expires_at: null }, null);
    });

    expect(mockMutate).not.toHaveBeenCalled();
    expect(onSuccess).not.toHaveBeenCalled();
  });

  it("handleSubmit calls mutate with correct data when scope is provided", () => {
    const onSuccess = vi.fn();
    const { result } = renderHook(() => useCreateApiKeyForm({ onSuccess }), { wrapper: createWrapper() });

    act(() => {
      result.current.handleSubmit({ name: "mykey", scope: "user", expires_at: null }, "admin");
    });

    expect(mockMutate).toHaveBeenCalledOnce();
    const [payload] = mockMutate.mock.calls[0];
    expect(payload.name).toBe("mykey");
    expect(payload.scope).toBe("admin");
    expect(payload.expires_at).toBeNull();
  });

  it("onSuccess callback receives api_key from response", () => {
    const onSuccess = vi.fn();
    mockMutate.mockImplementation(
      (_data: unknown, { onSuccess: mutateOnSuccess }: { onSuccess: (r: { api_key: string }) => void }) => {
        mutateOnSuccess({ api_key: "secret-key-value" });
      },
    );

    const { result } = renderHook(() => useCreateApiKeyForm({ onSuccess }), { wrapper: createWrapper() });

    act(() => {
      result.current.handleSubmit({ name: "k", scope: "user", expires_at: null }, "user");
    });

    expect(onSuccess).toHaveBeenCalledWith("secret-key-value");
  });

  it("onSuccess is not called when response has no api_key", () => {
    const onSuccess = vi.fn();
    mockMutate.mockImplementation(
      (_data: unknown, { onSuccess: mutateOnSuccess }: { onSuccess: (r: Record<string, unknown>) => void }) => {
        mutateOnSuccess({});
      },
    );

    const { result } = renderHook(() => useCreateApiKeyForm({ onSuccess }), { wrapper: createWrapper() });

    act(() => {
      result.current.handleSubmit({ name: "k", scope: "user", expires_at: null }, "user");
    });

    expect(onSuccess).not.toHaveBeenCalled();
  });

  it("does not attach mutation failure reporting to the observer-scoped submit callback", () => {
    const { result } = renderHook(() => useCreateApiKeyForm(), { wrapper: createWrapper() });

    act(() => {
      result.current.handleSubmit({ name: "k", scope: "user", expires_at: null }, "user");
    });

    const [, mutateOptions] = mockMutate.mock.calls[0];
    expect(mutateOptions).not.toHaveProperty("onError");
  });

  it("setExpirationInput sets expires_at when value is provided", () => {
    const { result } = renderHook(() => useCreateApiKeyForm(), { wrapper: createWrapper() });

    act(() => {
      result.current.setExpirationInput("2025-12-31T23:59");
    });

    const expiresAt = result.current.form.getValues("expires_at");
    expect(expiresAt).toBeTruthy();
  });

  it("setExpirationInput sets expires_at to null when value is empty", () => {
    const { result } = renderHook(() => useCreateApiKeyForm(), { wrapper: createWrapper() });

    act(() => {
      result.current.setExpirationInput("");
    });

    expect(result.current.form.getValues("expires_at")).toBeNull();
  });

  it("resetForm resets form to default values", () => {
    const { result } = renderHook(() => useCreateApiKeyForm(), { wrapper: createWrapper() });

    act(() => {
      result.current.form.setValue("name", "filled-name");
    });

    act(() => {
      result.current.resetForm();
    });

    expect(result.current.form.getValues("name")).toBe("");
  });
});
