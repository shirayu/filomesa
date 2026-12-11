import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { I18nextProvider } from "react-i18next";
import { MemoryRouter } from "react-router";
import { toast } from "sonner";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { NotificationPortAdapter } from "@/features/notifications/NotificationPortAdapter";
import { NotificationProvider, useNotificationHistory } from "@/features/notifications/NotificationProvider";
import { authRecoveryService } from "@/hooks/auth/authRecoveryService";
import i18n from "@/lib/i18n";
import { useRefreshLlmCatalog, useUpdateMediaSettings } from "./useSettings";

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
    warning: vi.fn(),
    info: vi.fn(),
  },
}));

vi.mock("react-router", async () => {
  const actual = await vi.importActual<typeof import("react-router")>("react-router");
  return {
    ...actual,
    useNavigate: () => vi.fn(),
  };
});

vi.mock("@/hooks/auth/authService", () => ({
  authService: {
    refreshToken: vi.fn(),
    getCurrentUser: vi.fn(),
  },
}));

const mockUpdateMediaSettings = vi.fn();
const mockRefreshLlmCatalog = vi.fn();

vi.mock("@/types/api/sdk.gen", () => ({
  updateMediaSettingsApiAdminSettingsMediaPut: (...args: unknown[]) => mockUpdateMediaSettings(...args),
  refreshLlmCatalogApiAdminSettingsLlmCatalogRefreshPost: (...args: unknown[]) => mockRefreshLlmCatalog(...args),
}));

vi.mock("@/lib/api-client", () => ({
  apiClient: { name: "api-client" },
}));

const createWrapper = (queryClient: QueryClient) => {
  return ({ children }: { children: ReactNode }) => (
    <I18nextProvider i18n={i18n}>
      <MemoryRouter>
        <QueryClientProvider client={queryClient}>
          <NotificationProvider>
            <NotificationPortAdapter>{children}</NotificationPortAdapter>
          </NotificationProvider>
        </QueryClientProvider>
      </MemoryRouter>
    </I18nextProvider>
  );
};

const useHarness = () => ({
  updateMediaSettings: useUpdateMediaSettings(),
  refreshLlmCatalog: useRefreshLlmCatalog(),
  history: useNotificationHistory(),
});

describe("settings mutation reason-specific toast reporting", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    authRecoveryService.resetForTesting();
  });

  it("reports a reason-specific toast and history reason when the update response has no data", async () => {
    const queryClient = new QueryClient();
    mockUpdateMediaSettings.mockResolvedValue({ data: undefined });

    const { result } = renderHook(() => useHarness(), { wrapper: createWrapper(queryClient) });

    await act(async () => {
      await expect(result.current.updateMediaSettings.mutateAsync({ small_image_quality: 90 })).rejects.toThrow();
    });

    const expectedMessage =
      "The server accepted the settings update but did not return the updated settings. Please try again.";
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith(expectedMessage, expect.anything()));
    await waitFor(() => {
      expect(result.current.history).toHaveLength(1);
      expect(result.current.history[0]?.source).toBe("settings");
      expect(result.current.history[0]?.message).toBe(expectedMessage);
      expect(result.current.history[0]?.error?.reason).toBe(expectedMessage);
    });
  });

  it("reports a reason-specific toast and history reason when the catalog refresh response has no data", async () => {
    const queryClient = new QueryClient();
    mockRefreshLlmCatalog.mockResolvedValue({ data: undefined });

    const { result } = renderHook(() => useHarness(), { wrapper: createWrapper(queryClient) });

    await act(async () => {
      await expect(result.current.refreshLlmCatalog.mutateAsync()).rejects.toThrow();
    });

    const expectedMessage = "The server accepted the catalog refresh but did not return a result. Please try again.";
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith(expectedMessage, expect.anything()));
    await waitFor(() => {
      expect(result.current.history).toHaveLength(1);
      expect(result.current.history[0]?.source).toBe("settings");
      expect(result.current.history[0]?.message).toBe(expectedMessage);
      expect(result.current.history[0]?.error?.reason).toBe(expectedMessage);
    });
  });

  it("does not leak raw settings payload data into the toast or history", async () => {
    const queryClient = new QueryClient();
    mockUpdateMediaSettings.mockResolvedValue({ data: undefined });

    const { result } = renderHook(() => useHarness(), { wrapper: createWrapper(queryClient) });

    await act(async () => {
      await expect(result.current.updateMediaSettings.mutateAsync({ small_image_quality: 9001 })).rejects.toThrow();
    });

    await waitFor(() => expect(toast.error).toHaveBeenCalledTimes(1));
    expect(toast.error).not.toHaveBeenCalledWith(expect.stringContaining("9001"), expect.anything());
    await waitFor(() => expect(result.current.history).toHaveLength(1));
    expect(JSON.stringify(result.current.history[0])).not.toContain("9001");
  });

  it("keeps the fixed operation message for a backend rejection", async () => {
    const queryClient = new QueryClient();
    mockUpdateMediaSettings.mockRejectedValue({
      status: 400,
      error_code: "error.media.unsupportedMimeType",
      category: "media",
    });

    const { result } = renderHook(() => useHarness(), { wrapper: createWrapper(queryClient) });

    await act(async () => {
      await expect(result.current.updateMediaSettings.mutateAsync({ small_image_quality: 90 })).rejects.toBeTruthy();
    });

    await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Failed to save system settings", expect.anything()));
  });
});
