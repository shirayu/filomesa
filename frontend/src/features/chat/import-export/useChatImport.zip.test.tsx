import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { apiClient } from "@/lib/api-client";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import { useChatImport } from "./useChatImport";

const mockNavigate = vi.fn();
const mockHandleError = vi.fn();
const sdkMocks = vi.hoisted(() => ({
  importChatSessionApiSessionsImportPost: vi.fn(),
  importChatSessionZipApiSessionsImportZipPost: vi.fn(),
}));
const { importChatSessionApiSessionsImportPost, importChatSessionZipApiSessionsImportZipPost } = sdkMocks;
const mockApiClient = vi.hoisted(() => ({ mock: true }));

vi.mock("react-router", async () => {
  const actual = await vi.importActual<typeof import("react-router")>("react-router");
  return { ...actual, useNavigate: () => mockNavigate };
});

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({ handleError: mockHandleError, handleSuccess: vi.fn() }),
}));

vi.mock("@/lib/api-client", () => ({ apiClient: mockApiClient }));
vi.mock("@/types/api/sdk.gen", () => sdkMocks);

describe("useChatImport ZIP support", () => {
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={new QueryClient()}>{children}</QueryClientProvider>
  );

  it("sends ZIP files directly to the ZIP import endpoint and exposes its loading state", async () => {
    let resolveImport: ((value: unknown) => void) | undefined;
    importChatSessionZipApiSessionsImportZipPost.mockReturnValue(
      new Promise((resolve) => {
        resolveImport = resolve;
      }),
    );
    const file = new File(["not JSON"], "chat-export.zip", { type: "application/zip" });
    const { result } = renderHook(() => useChatImport(), { wrapper });

    let importPromise: Promise<void> | undefined;
    act(() => {
      importPromise = result.current.handleImportFromFile(file);
    });
    expect(result.current.isImporting).toBe(true);

    await act(async () => {
      resolveImport?.({ data: { session: { id: buildSessionId("zip-session") } }, error: null });
      await importPromise;
    });

    expect(importChatSessionZipApiSessionsImportZipPost).toHaveBeenCalledWith({
      client: apiClient,
      body: { file },
    });
    expect(importChatSessionApiSessionsImportPost).not.toHaveBeenCalled();
    expect(result.current.isImporting).toBe(false);
    expect(mockNavigate).toHaveBeenCalledWith(`/chat/${buildSessionId("zip-session")}`);
  });
});
