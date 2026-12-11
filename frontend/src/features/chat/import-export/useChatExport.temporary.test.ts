import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { buildMediaAssetId, buildMessageId, buildUserId } from "@/test/utils/semantic-type-builders";
import { AUTH_STATUS } from "@/types/api/contracts.gen";
import type { Message } from "@/types/chat";
import { TemporaryChatExportFailure } from "../sessions/temporaryChatExport";
import { useChatExport } from "./useChatExport";

const mockUseUserSetting = vi.fn();
const mockUseAuth = vi.fn();
const mockUpdateSetting = vi.fn();
const mockNotify = vi.fn();
const mockExportTemporaryChat = vi.fn();

vi.mock("@/hooks/auth/useAuth", () => ({ useAuth: (...args: unknown[]) => mockUseAuth(...args) }));
vi.mock("@/hooks/useUserSetting", () => ({
  useUserSetting: (...args: unknown[]) => mockUseUserSetting(...args),
}));
vi.mock("@/hooks/useNotifications", () => ({
  useNotificationActions: () => ({ notify: mockNotify }),
}));
vi.mock("@/hooks/useSettingMutations", () => ({
  useSettingMutations: () => ({ updateChatSetting: mockUpdateSetting }),
}));
vi.mock("../sessions/chatSessionService", () => ({
  chatSessionService: { exportTemporaryChat: (...args: unknown[]) => mockExportTemporaryChat(...args) },
}));

const createMessage = (overrides?: Partial<Message>): Message => ({
  id: buildMessageId("msg-1"),
  role: "user",
  parts: [{ type: "text", text: "hello" }],
  session_id: null,
  user_id: buildUserId("user-1"),
  parent_chat_message_id: null,
  created_at: "2024-01-01T00:00:00.000Z",
  isStreaming: false,
  ...overrides,
});

describe("useChatExport temporary server consumer", () => {
  const originalCreateElement = document.createElement.bind(document);
  let createdAnchor: HTMLAnchorElement | null = null;
  let createObjectURLSpy: ReturnType<typeof vi.spyOn>;
  let revokeObjectURLSpy: ReturnType<typeof vi.spyOn>;
  let clickSpy: ReturnType<typeof vi.spyOn>;
  let createElementSpy: ReturnType<typeof vi.spyOn>;

  beforeEach(() => {
    mockUseAuth.mockReturnValue({ authStatus: AUTH_STATUS.AUTHENTICATED });
    mockUseUserSetting.mockReturnValue({ setting: { settings: { chat: { export: { chat_export_format: "json" } } } } });
    mockExportTemporaryChat.mockReset();
    mockNotify.mockReset();
    createdAnchor = null;
    createObjectURLSpy = vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:temporary");
    revokeObjectURLSpy = vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => undefined);
    clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);
    createElementSpy = vi
      .spyOn(document, "createElement")
      .mockImplementation((tagName: string, options?: ElementCreationOptions) => {
        const element = originalCreateElement(tagName, options);
        if (tagName.toLowerCase() === "a" && element instanceof HTMLAnchorElement) createdAnchor = element;
        return element;
      });
  });

  afterEach(() => {
    createObjectURLSpy.mockRestore();
    revokeObjectURLSpy.mockRestore();
    clickSpy.mockRestore();
    createElementSpy.mockRestore();
    vi.useRealTimers();
  });

  it.each([
    ["json", false, "application/json", "chat-export-2025-01-01T00-00-00.json"],
    ["toml", false, "application/toml", "chat-export-2025-01-01T00-00-00.toml"],
    ["json", true, "application/zip", "chat-export-2025-01-01T00-00-00.zip"],
    ["toml", true, "application/zip", "chat-export-2025-01-01T00-00-00.zip"],
  ] as const)("downloads server response for %s media=%s", async (format, includeMedia, mimeType, filename) => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2025-01-01T00:00:00.987Z"));
    mockUseUserSetting.mockReturnValue({
      setting: {
        settings: { chat: { export: { chat_export_format: format, chat_export_include_media: includeMedia } } },
      },
    });
    mockExportTemporaryChat.mockResolvedValue({
      blob: new Blob(["server-export"]),
      mimeType,
      skippedMediaCount: includeMedia ? 2 : 0,
    });
    const message = createMessage({
      id: buildMessageId("temporary-export-message"),
      role: "assistant",
      parts: [
        { type: "text", text: "answer" },
        { type: "document", media_asset_id: buildMediaAssetId("document-asset"), media_type: "application/pdf" },
        { type: "output_audio", media_asset_id: buildMediaAssetId("audio-asset"), media_type: "audio/mpeg" },
        { type: "future_part", payload: { value: 1 } },
      ],
      generation_request: { model: "model-1" },
      generation_result: { finish_reason: "stop" },
    });

    const { result } = renderHook(() => useChatExport());
    await act(async () => {
      await result.current.exportChat([message], null, "Temporary title");
    });

    expect(mockExportTemporaryChat).toHaveBeenCalledWith(
      {
        session_title: "Temporary title",
        messages: [
          {
            id: buildMessageId("temporary-export-message"),
            parent_chat_message_id: null,
            created_at: "2024-01-01T00:00:00.000Z",
            role: "assistant",
            parts: [
              { type: "text", text: "answer" },
              { type: "document", media_asset_id: buildMediaAssetId("document-asset"), media_type: "application/pdf" },
              { type: "output_audio", media_asset_id: buildMediaAssetId("audio-asset"), media_type: "audio/mpeg" },
              { type: "future_part", payload: { value: 1 } },
            ],
            generation_request: { model: "model-1" },
            generation_result: { finish_reason: "stop" },
            generation_telemetry: null,
            continuation_source_message_id: null,
            edited_source_message_id: null,
          },
        ],
      },
      format,
      includeMedia,
    );
    expect(createdAnchor?.download).toBe(filename);
    expect(URL.createObjectURL).toHaveBeenCalledOnce();
    expect(mockNotify).toHaveBeenCalledTimes(includeMedia ? 1 : 0);
    if (includeMedia) {
      expect(mockNotify).toHaveBeenCalledWith(
        expect.objectContaining({ message: "Some media files were not included in the export." }),
      );
    }
  });

  it.each([401, 408, 429, 500, 599])("falls back once for temporary HTTP %s", async (status) => {
    mockUseUserSetting.mockReturnValue({
      setting: { settings: { chat: { export: { chat_export_format: "toml", chat_export_include_media: true } } } },
    });
    mockExportTemporaryChat.mockRejectedValue(new TemporaryChatExportFailure("http", status));
    const { result } = renderHook(() => useChatExport());
    await act(async () => {
      await result.current.exportChat([createMessage()], null, "Temporary title");
    });

    expect(mockExportTemporaryChat).toHaveBeenCalledOnce();
    expect(URL.createObjectURL).toHaveBeenCalledOnce();
    expect(createdAnchor?.download).toMatch(/\.zip$/);
    expect(mockNotify).toHaveBeenCalledWith(
      expect.objectContaining({
        message: "The server export is unavailable; downloading a ZIP with JSON only.",
      }),
    );
  });

  it.each(["deadline", "network"] as const)("falls back for %s failures", async (kind) => {
    mockUseUserSetting.mockReturnValue({
      setting: { settings: { chat: { export: { chat_export_format: "toml", chat_export_include_media: true } } } },
    });
    mockExportTemporaryChat.mockRejectedValue(new TemporaryChatExportFailure(kind));
    const { result } = renderHook(() => useChatExport());

    await act(async () => {
      await result.current.exportChat([createMessage()], null, "Temporary title");
    });

    expect(mockExportTemporaryChat).toHaveBeenCalledOnce();
    expect(URL.createObjectURL).toHaveBeenCalledOnce();
    expect(createdAnchor?.download).toMatch(/\.zip$/);
    expect(mockNotify).toHaveBeenCalledWith(
      expect.objectContaining({ message: "The server export is unavailable; downloading a ZIP with JSON only." }),
    );
  });

  it.each([400, 422, 499])("does not fall back for permanent HTTP %s", async (status) => {
    const error = new TemporaryChatExportFailure("http", status);
    mockExportTemporaryChat.mockRejectedValue(error);
    const { result } = renderHook(() => useChatExport());

    await expect(
      act(async () => {
        await result.current.exportChat([createMessage()], null, "Temporary title");
      }),
    ).rejects.toEqual(error);
    expect(mockExportTemporaryChat).toHaveBeenCalledOnce();
    expect(URL.createObjectURL).not.toHaveBeenCalled();
    expect(mockNotify).not.toHaveBeenCalled();
  });

  it("does not fall back for a successful response contract violation", async () => {
    const error = new Error("Temporary chat export returned an unexpected MIME type");
    mockExportTemporaryChat.mockRejectedValue(error);
    const { result } = renderHook(() => useChatExport());

    await expect(
      act(async () => {
        await result.current.exportChat([createMessage()], null, "Temporary title");
      }),
    ).rejects.toEqual(error);
    expect(URL.createObjectURL).not.toHaveBeenCalled();
  });
});
