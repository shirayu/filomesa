import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiClient } from "@/lib/api-client";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import { useChatImport } from "./useChatImport";

const mockNavigate = vi.fn();
const mockHandleError = vi.fn();
const sdkMocks = vi.hoisted(() => ({
  importChatSessionApiSessionsImportPost: vi.fn(),
  importChatSessionZipApiSessionsImportZipPost: vi.fn(),
  importChatSessionZipTemporaryApiSessionsImportZipTemporaryPost: vi.fn(),
}));
const {
  importChatSessionApiSessionsImportPost,
  importChatSessionZipApiSessionsImportZipPost,
  importChatSessionZipTemporaryApiSessionsImportZipTemporaryPost,
} = sdkMocks;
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
  beforeEach(() => {
    vi.clearAllMocks();
  });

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

  it("loads the temporary ZIP response into the destination captured when import starts", async () => {
    let resolveImport: ((value: unknown) => void) | undefined;
    importChatSessionZipTemporaryApiSessionsImportZipTemporaryPost.mockReturnValue(
      new Promise((resolve) => {
        resolveImport = resolve;
      }),
    );
    const loadTemporary = vi.fn();
    const queryClient = new QueryClient();
    const invalidateQueries = vi.spyOn(queryClient, "invalidateQueries");
    const testWrapper = ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    );
    const file = new File(["archive"], "chat-export.zip", { type: "application/zip" });
    const { result, rerender } = renderHook(
      ({ temporary }: { temporary: boolean }) =>
        useChatImport(undefined, undefined, {
          destination: temporary ? { kind: "temporary", load: loadTemporary } : { kind: "saved" },
        }),
      { initialProps: { temporary: true }, wrapper: testWrapper },
    );

    let importPromise: Promise<void> | undefined;
    act(() => {
      importPromise = result.current.handleImportFromFile(file);
    });
    rerender({ temporary: false });

    const temporaryResponse = {
      title: "Imported temporary ZIP",
      messages: [
        {
          id: "00000000-0000-7000-8000-000000000101",
          role: "user",
          parts: [
            { type: "text", text: "Attached image" },
            {
              type: "image",
              media_type: "image/png",
              media_asset_id: "00000000-0000-7000-8000-000000000201",
              filename: "diagram.png",
              original_size_bytes: 731,
            },
          ],
          session_id: null,
          user_id: null,
          parent_chat_message_id: null,
          created_at: "2026-12-16T10:00:00Z",
        },
        {
          id: "00000000-0000-7000-8000-000000000102",
          role: "assistant",
          parts: [{ type: "text", text: "Imported reply" }],
          session_id: null,
          user_id: null,
          parent_chat_message_id: "00000000-0000-7000-8000-000000000101",
          continuation_source_message_id: "00000000-0000-7000-8000-000000000101",
          edited_source_message_id: null,
          created_at: "2026-12-16T10:01:00Z",
        },
      ],
    };
    await act(async () => {
      resolveImport?.({ data: temporaryResponse, error: null });
      await importPromise;
    });

    expect(importChatSessionZipTemporaryApiSessionsImportZipTemporaryPost).toHaveBeenCalledWith({
      client: apiClient,
      body: { file },
    });
    expect(importChatSessionZipApiSessionsImportZipPost).not.toHaveBeenCalled();
    expect(importChatSessionApiSessionsImportPost).not.toHaveBeenCalled();
    expect(loadTemporary).toHaveBeenCalledWith(
      temporaryResponse.messages.map((message) => ({ ...message, isStreaming: false })),
      "Imported temporary ZIP",
    );
    expect(invalidateQueries).not.toHaveBeenCalled();
    expect(mockNavigate).not.toHaveBeenCalled();
  });

  it.each([
    ["HTTP 401", { data: null, error: { status: 401 } }],
    ["API error", { data: null, error: { status: 500 } }],
  ])("keeps temporary chat unchanged after a temporary ZIP %s", async (_label, response) => {
    importChatSessionZipTemporaryApiSessionsImportZipTemporaryPost.mockResolvedValue(response);
    const loadTemporary = vi.fn();
    const onError = vi.fn();
    const file = new File(["archive"], "chat-export.zip", { type: "application/zip" });
    const { result } = renderHook(
      () =>
        useChatImport(undefined, onError, {
          destination: { kind: "temporary", load: loadTemporary },
        }),
      { wrapper },
    );

    await expect(
      act(async () => {
        await result.current.handleImportFromFile(file);
      }),
    ).rejects.toThrow();

    expect(loadTemporary).not.toHaveBeenCalled();
    expect(onError).toHaveBeenCalledOnce();
    expect(importChatSessionZipApiSessionsImportZipPost).not.toHaveBeenCalled();
    expect(mockNavigate).not.toHaveBeenCalled();
  });

  it("keeps temporary chat unchanged after a temporary ZIP network failure", async () => {
    importChatSessionZipTemporaryApiSessionsImportZipTemporaryPost.mockRejectedValue(new Error("network down"));
    const loadTemporary = vi.fn();
    const onError = vi.fn();
    const file = new File(["archive"], "chat-export.zip", { type: "application/zip" });
    const { result } = renderHook(
      () =>
        useChatImport(undefined, onError, {
          destination: { kind: "temporary", load: loadTemporary },
        }),
      { wrapper },
    );

    await expect(
      act(async () => {
        await result.current.handleImportFromFile(file);
      }),
    ).rejects.toThrow("network down");

    expect(loadTemporary).not.toHaveBeenCalled();
    expect(onError).toHaveBeenCalledOnce();
    expect(mockNavigate).not.toHaveBeenCalled();
  });
});
