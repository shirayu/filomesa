import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import { useChatImport } from "./useChatImport";

const mockNavigate = vi.fn();
const sdkMocks = vi.hoisted(() => ({
  importChatSessionApiSessionsImportPost: vi.fn(),
  importChatSessionZipApiSessionsImportZipPost: vi.fn(),
  importChatSessionZipTemporaryApiSessionsImportZipTemporaryPost: vi.fn(),
}));
const { importChatSessionApiSessionsImportPost } = sdkMocks;
const mockApiClient = vi.hoisted(() => ({ mock: true }));

vi.mock("react-router", async () => {
  const actual = await vi.importActual<typeof import("react-router")>("react-router");
  return { ...actual, useNavigate: () => mockNavigate };
});

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({ handleError: vi.fn(), handleSuccess: vi.fn() }),
}));

vi.mock("@/lib/api-client", () => ({ apiClient: mockApiClient }));
vi.mock("@/types/api/sdk.gen", () => sdkMocks);

const TOML_CHAT_DOCUMENT = [
  "[[messages]]",
  'id = "00000000-0000-7000-8000-000000000101"',
  'role = "user"',
  'created_at = "2023-01-01T00:00:00.000Z"',
  'parts = [{ type = "text", text = "Imported TOML message" }]',
  "",
  "[export_info]",
  'format_version = "2.0"',
  'exported_at = "2023-01-01T00:00:00.000Z"',
  "",
  "[session]",
  'id = "00000000-0000-7000-8000-000000000001"',
  'title = "TOML Chat"',
  'user_id = "00000000-0000-7000-8000-000000000002"',
  'created_at = "2023-01-01T00:00:00.000Z"',
  'last_activity = "2023-01-01T00:00:00.000Z"',
  "revision = 1",
  "",
].join("\n");

const polyfillFileText = (): void => {
  if (!File.prototype.text) {
    File.prototype.text = async function (this: File) {
      return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => {
          if (typeof reader.result !== "string") {
            reject(new TypeError("FileReader returned a non-text result"));
            return;
          }
          resolve(reader.result);
        };
        reader.onerror = reject;
        reader.readAsText(this);
      });
    };
  }
};

describe("useChatImport TOML destination", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={new QueryClient()}>{children}</QueryClientProvider>
  );

  it("TOML file import uses the same temporary destination", async () => {
    polyfillFileText();
    const loadTemporary = vi.fn();
    const file = new File([TOML_CHAT_DOCUMENT], "chat-export.toml", { type: "application/toml" });
    const { result } = renderHook(
      () => useChatImport(undefined, undefined, { destination: { kind: "temporary", load: loadTemporary } }),
      { wrapper },
    );

    await act(async () => {
      await result.current.handleImportFromFile(file);
    });

    expect(loadTemporary).toHaveBeenCalledWith(
      [
        expect.objectContaining({
          id: "00000000-0000-7000-8000-000000000101",
          parts: [{ type: "text", text: "Imported TOML message" }],
          isStreaming: false,
        }),
      ],
      "TOML Chat",
    );
    expect(importChatSessionApiSessionsImportPost).not.toHaveBeenCalled();
    expect(mockNavigate).not.toHaveBeenCalled();
  });

  it("TOML file import uses the saved destination", async () => {
    polyfillFileText();
    importChatSessionApiSessionsImportPost.mockResolvedValue({
      data: { session: { id: buildSessionId("saved-toml-session") } },
      error: null,
    });
    const file = new File([TOML_CHAT_DOCUMENT], "chat-export.toml", { type: "application/toml" });
    const { result } = renderHook(() => useChatImport(undefined, undefined, { destination: { kind: "saved" } }), {
      wrapper,
    });

    await act(async () => {
      await result.current.handleImportFromFile(file);
    });

    expect(importChatSessionApiSessionsImportPost).toHaveBeenCalledOnce();
    expect(mockNavigate).toHaveBeenCalledWith(`/chat/${buildSessionId("saved-toml-session")}`);
  });
});
