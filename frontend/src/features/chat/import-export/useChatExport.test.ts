import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  buildMediaAssetId,
  buildMessageId,
  buildPartId,
  buildSessionId,
  buildUserId,
} from "@/test/utils/semantic-type-builders";
import { AUTH_STATUS, CHAT_EXPORT_SCOPE } from "@/types/api/contracts.gen";
import type { Message } from "@/types/chat";
import { parsePartId, trustedDurationMilliseconds } from "@/types/semantic-types.gen";
import { useChatExport } from "./useChatExport";

const mockUseUserSetting = vi.fn();
const mockUseAuth = vi.fn();
const mockUpdateSetting = vi.fn();
const mockNotify = vi.fn();
const mockExportChatSession = vi.fn();
const mockExportChatSessionToml = vi.fn();
const mockExportChatSessionZip = vi.fn();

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
  chatSessionService: {
    exportChatSession: (...args: unknown[]) => mockExportChatSession(...args),
    exportChatSessionToml: (...args: unknown[]) => mockExportChatSessionToml(...args),
    exportChatSessionZip: (...args: unknown[]) => mockExportChatSessionZip(...args),
  },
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

type GenericSpy = ReturnType<typeof vi.spyOn<object, never>>;

const readBlobText = async (blob: Blob | null) => {
  if (!blob) return "";
  if (typeof blob.text === "function") return blob.text();
  return await new Response(blob).text();
};

describe("useChatExport", () => {
  const originalCreateElement = document.createElement.bind(document);
  let createdAnchor: HTMLAnchorElement | null = null;
  let clickSpy: GenericSpy;
  let createObjectURLSpy: GenericSpy;
  let revokeObjectURLSpy: GenericSpy;
  let createElementSpy: GenericSpy;

  beforeEach(() => {
    mockUseAuth.mockReturnValue({ authStatus: AUTH_STATUS.AUTHENTICATED });
    mockUseUserSetting.mockReturnValue({
      setting: {
        settings: { chat: { export: { chat_export_format: "json", chat_export_scope: CHAT_EXPORT_SCOPE.FULL_TREE } } },
      },
    });
    mockExportChatSession.mockReset();
    mockExportChatSessionToml.mockReset();
    mockExportChatSessionZip.mockReset();
    mockUpdateSetting.mockReset();
    mockNotify.mockReset();
    createdAnchor = null;
    createObjectURLSpy = vi.spyOn(URL, "createObjectURL");
    revokeObjectURLSpy = vi.spyOn(URL, "revokeObjectURL");
    clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);
    createElementSpy = vi
      .spyOn(document, "createElement")
      .mockImplementation((tagName: string, options?: ElementCreationOptions) => {
        const element = originalCreateElement(tagName, options);
        if (tagName.toLowerCase() === "a") {
          if (element instanceof HTMLAnchorElement) {
            createdAnchor = element;
          }
        }
        return element;
      });
  });

  afterEach(() => {
    createObjectURLSpy.mockRestore();
    revokeObjectURLSpy.mockRestore();
    createElementSpy.mockRestore();
    clickSpy.mockRestore();
    vi.useRealTimers();
  });

  it("updates setting when format is changed", async () => {
    const { result } = renderHook(() => useChatExport());

    await act(async () => {
      await result.current.handleFormatChange("toml");
    });

    expect(mockUpdateSetting).toHaveBeenCalledWith({
      export: { chat_export_format: "toml", chat_export_scope: CHAT_EXPORT_SCOPE.FULL_TREE },
    });
  });

  it("exports chat using server data when sessionId is provided", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2025-01-01T00:00:00.987Z"));
    let capturedBlob: Blob | null = null;
    createObjectURLSpy.mockImplementation((value: Blob | MediaSource) => {
      if (value instanceof Blob) {
        capturedBlob = value;
      }
      return "blob:json";
    });
    revokeObjectURLSpy.mockImplementation(() => undefined);

    mockExportChatSession.mockResolvedValue({
      export_info: {
        format_version: "2.0",
        exported_at: "2024-02-01T00:00:00.000Z",
      },
      session: {
        id: buildSessionId("session-1"),
        title: "Session",
        user_id: "user",
        created_at: "2024",
        last_activity: "2024",
      },
      messages: [createMessage()],
      workflow_execution_history: {
        entries: [],
        next_cursor: null,
      },
    });

    const { result } = renderHook(() => useChatExport());

    await act(async () => {
      await result.current.exportChat([createMessage()], buildSessionId("session-1"));
    });

    expect(mockExportChatSession).toHaveBeenCalledWith(buildSessionId("session-1"));
    expect(clickSpy).toHaveBeenCalled();
    expect(createdAnchor?.download).toBe("chat-export-2025-01-01T00-00-00.json");
    expect(capturedBlob).not.toBeNull();
    await expect(capturedBlob!.text()).resolves.toContain('"session"');
  });

  it("does not fall back to local messages when persisted session export fails", async () => {
    mockUseUserSetting.mockReturnValue({
      setting: { settings: { chat: { export: { chat_export_format: "json" } } } },
    });
    mockExportChatSession.mockRejectedValue(new Error("network"));
    const consoleErrorSpy = vi.spyOn(console, "error").mockImplementation(() => {});

    const { result } = renderHook(() => useChatExport());

    await expect(
      act(async () => {
        await result.current.exportChat([createMessage()], buildSessionId("persisted-session"), "Server title");
      }),
    ).rejects.toThrow("network");

    expect(createObjectURLSpy).not.toHaveBeenCalled();
    expect(clickSpy).not.toHaveBeenCalled();
    expect(createdAnchor).toBeNull();
    consoleErrorSpy.mockRestore();
  });

  it("downloads the backend-rendered TOML document for a persisted session without local formatting", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2025-01-01T00:00:00.987Z"));
    mockUseUserSetting.mockReturnValue({
      setting: {
        settings: { chat: { export: { chat_export_format: "toml", chat_export_scope: CHAT_EXPORT_SCOPE.FULL_TREE } } },
      },
    });
    let capturedBlob: Blob | null = null;
    createObjectURLSpy.mockImplementation((value: Blob | MediaSource) => {
      if (value instanceof Blob) {
        capturedBlob = value;
      }
      return "blob:toml";
    });
    revokeObjectURLSpy.mockImplementation(() => undefined);
    mockExportChatSessionToml.mockResolvedValue('title = "Session"\n');

    const { result } = renderHook(() => useChatExport());

    await act(async () => {
      await result.current.exportChat([createMessage()], buildSessionId("session-1"));
    });

    expect(mockExportChatSessionToml).toHaveBeenCalledWith(buildSessionId("session-1"), null);
    expect(mockExportChatSession).not.toHaveBeenCalled();
    expect(createdAnchor?.download).toBe("chat-export-2025-01-01T00-00-00.toml");
    await expect(readBlobText(capturedBlob)).resolves.toBe('title = "Session"\n');
  });

  it("falls back to a JSON-only download with a warning toast when TOML is selected without a persisted session", async () => {
    mockUseAuth.mockReturnValue({ authStatus: AUTH_STATUS.EXPIRED });
    mockUseUserSetting.mockReturnValue({
      setting: { settings: { chat: { export: { chat_export_format: "toml" } } } },
    });
    let capturedBlob: Blob | null = null;
    createObjectURLSpy.mockImplementation((value: Blob | MediaSource) => {
      if (value instanceof Blob) {
        capturedBlob = value;
      }
      return "blob:fallback-toml-warning";
    });
    revokeObjectURLSpy.mockImplementation(() => undefined);

    const { result } = renderHook(() => useChatExport());

    await act(async () => {
      await result.current.exportChat([createMessage()], null, "Unsaved chat");
    });

    expect(mockExportChatSessionToml).not.toHaveBeenCalled();
    expect(mockNotify).toHaveBeenCalledWith(
      expect.objectContaining({
        level: "warning",
        message: "The server export is unavailable; downloading this chat as JSON.",
      }),
    );
    expect(createdAnchor?.download ?? "").toMatch(/\.json$/);
    expect(capturedBlob).not.toBeNull();
  });

  it("downloads a JSON-only ZIP when media inclusion is enabled for a temporary chat", async () => {
    mockUseAuth.mockReturnValue({ authStatus: AUTH_STATUS.EXPIRED });
    mockUseUserSetting.mockReturnValue({
      setting: { settings: { chat: { export: { chat_export_format: "toml", chat_export_include_media: true } } } },
    });
    let capturedBlob: Blob | null = null;
    createObjectURLSpy.mockImplementation((value: Blob | MediaSource) => {
      if (value instanceof Blob) capturedBlob = value;
      return "blob:temp-zip-fallback";
    });
    revokeObjectURLSpy.mockImplementation(() => undefined);

    const { result } = renderHook(() => useChatExport());

    await act(async () => {
      await result.current.exportChat([createMessage()], null, "Temporary chat");
    });

    expect(mockExportChatSessionZip).not.toHaveBeenCalled();
    expect(mockNotify).toHaveBeenCalledWith(
      expect.objectContaining({
        level: "warning",
        message: "The server export is unavailable; downloading a ZIP with JSON only.",
      }),
    );
    expect(createdAnchor?.download ?? "").toMatch(/\.zip$/);
    expect(capturedBlob!.type).toBe("application/zip");
  });

  it("uses provided session title when building temp JSON export", async () => {
    mockUseAuth.mockReturnValue({ authStatus: AUTH_STATUS.EXPIRED });
    let capturedBlob: Blob | null = null;
    createObjectURLSpy.mockImplementation((value: Blob | MediaSource) => {
      if (value instanceof Blob) {
        capturedBlob = value;
      }
      return "blob:json-fallback";
    });
    revokeObjectURLSpy.mockImplementation(() => undefined);

    const { result } = renderHook(() => useChatExport());

    await act(async () => {
      await result.current.exportChat([createMessage()], null, "Existing Session");
    });

    const body = await readBlobText(capturedBlob);
    const parsed = JSON.parse(body);
    expect(parsed.session.title).toBe("Existing Session");
    expect(parsed.session.id).toBeNull();
  });

  it("builds fallback export payload with session and message fields", async () => {
    mockUseAuth.mockReturnValue({ authStatus: AUTH_STATUS.EXPIRED });
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2024-03-01T12:00:00.000Z"));

    let capturedBlob: Blob | null = null;
    createObjectURLSpy.mockImplementation((value: Blob | MediaSource) => {
      if (value instanceof Blob) {
        capturedBlob = value;
      }
      return "blob:fallback-json";
    });
    revokeObjectURLSpy.mockImplementation(() => undefined);

    const firstMessage = createMessage({ id: buildMessageId("m1"), parent_chat_message_id: null });
    const secondMessage = createMessage({
      id: buildMessageId("m2"),
      parent_chat_message_id: buildMessageId("m1"),
      role: "assistant",
    });

    const { result } = renderHook(() => useChatExport());

    await act(async () => {
      await result.current.exportChat([firstMessage, secondMessage], null, "Temp Chat");
    });

    expect(mockExportChatSession).not.toHaveBeenCalled();

    const body = await readBlobText(capturedBlob);
    const parsed = JSON.parse(body);

    expect(parsed.export_info.format_version).toBe("5.0");
    expect(parsed.export_info.exported_at).toBe("2024-03-01T12:00:00.000Z");
    expect(parsed.session).toMatchObject({
      id: null,
      title: "Temp Chat",
      user_id: null,
    });
    expect(parsed.messages).toEqual([
      expect.objectContaining({
        id: buildMessageId("m1"),
        role: "user",
        parts: [{ type: "text", text: "hello" }],
        parent_chat_message_id: null,
      }),
      expect.objectContaining({
        id: buildMessageId("m2"),
        role: "assistant",
        parent_chat_message_id: buildMessageId("m1"),
      }),
    ]);

    vi.useRealTimers();
  });

  it("canonicalizes fallback export messages instead of dumping UI state", async () => {
    mockUseAuth.mockReturnValue({ authStatus: AUTH_STATUS.EXPIRED });
    let capturedBlob: Blob | null = null;
    createObjectURLSpy.mockImplementation((value: Blob | MediaSource) => {
      if (value instanceof Blob) {
        capturedBlob = value;
      }
      return "blob:canonical-fallback-json";
    });
    revokeObjectURLSpy.mockImplementation(() => undefined);
    const consoleDebugSpy = vi.spyOn(console, "debug").mockImplementation(() => {});
    const answerPartId = parsePartId("00000000-0000-4000-8000-000000000701");
    const droppedPartId = parsePartId("00000000-0000-4000-8000-000000000702");

    const message = createMessage({
      id: buildMessageId("m-canonical"),
      role: "assistant",
      isStreaming: true,
      parts: [
        { id: answerPartId, type: "text", text: "Answer" },
        {
          id: buildPartId("image-part"),
          type: "image",
          media_type: "image/png",
          media_asset_id: buildMediaAssetId("asset-1"),
          display_url: "/display",
          full_url: "/full",
          download_url: "/download",
        },
      ],
      generation_telemetry: {
        time_to_first_token_ms: trustedDurationMilliseconds(25),
        part_telemetry: {
          [answerPartId]: { source: "answer" },
          [droppedPartId]: { source: "stale" },
        },
        transition_telemetry: [
          { from_part_id: droppedPartId, to_part_id: answerPartId, kind: "reasoning_to_answer" },
          { from_part_id: answerPartId, to_part_id: null, kind: "reasoning_to_answer" },
        ],
      },
    });

    const { result } = renderHook(() => useChatExport());

    await act(async () => {
      await result.current.exportChat([message], null, "Canonical fallback");
    });

    const parsed = JSON.parse(await readBlobText(capturedBlob));
    expect(parsed.messages[0]).not.toHaveProperty("isStreaming");
    expect(parsed.messages[0].parts[1]).toEqual({
      id: buildPartId("image-part"),
      type: "image",
      media_type: "image/png",
      media_asset_id: buildMediaAssetId("asset-1"),
    });
    expect(parsed.messages[0].generation_telemetry).toMatchObject({
      time_to_first_token_ms: 25,
      part_telemetry: { [answerPartId]: { source: "answer" } },
      transition_telemetry: [{ from_part_id: answerPartId, to_part_id: null, kind: "reasoning_to_answer" }],
    });
    expect(consoleDebugSpy).toHaveBeenCalledWith(
      "Dropped invalid generation telemetry references before saving chat message.",
      expect.objectContaining({ messageId: buildMessageId("m-canonical"), droppedRefs: 2 }),
    );
    consoleDebugSpy.mockRestore();
  });

  it("preserves reasoning parts in fallback export payload", async () => {
    mockUseAuth.mockReturnValue({ authStatus: AUTH_STATUS.EXPIRED });
    let capturedBlob: Blob | null = null;
    createObjectURLSpy.mockImplementation((value: Blob | MediaSource) => {
      if (value instanceof Blob) {
        capturedBlob = value;
      }
      return "blob:reasoning-json";
    });
    revokeObjectURLSpy.mockImplementation(() => undefined);

    const assistantMessage = createMessage({
      id: buildMessageId("m-reasoning"),
      role: "assistant",
      parts: [
        { type: "text", text: "Final answer" },
        { type: "reasoning", thinking: "Reasoning for export" },
      ],
      generation_request: { model: "gpt-4" },
    });

    const { result } = renderHook(() => useChatExport());

    await act(async () => {
      await result.current.exportChat([assistantMessage], null, "Reasoning Session");
    });

    const body = await readBlobText(capturedBlob);
    const parsed = JSON.parse(body);

    expect(parsed.messages).toEqual([
      expect.objectContaining({
        id: buildMessageId("m-reasoning"),
        parts: [
          { type: "text", text: "Final answer" },
          { type: "reasoning", thinking: "Reasoning for export" },
        ],
      }),
    ]);
  });

  it("includes continuation_source_message_id and edited_source_message_id in fallback export payload", async () => {
    mockUseAuth.mockReturnValue({ authStatus: AUTH_STATUS.EXPIRED });
    let capturedBlob: Blob | null = null;
    createObjectURLSpy.mockImplementation((value: Blob | MediaSource) => {
      if (value instanceof Blob) {
        capturedBlob = value;
      }
      return "blob:rel-ids-json";
    });
    revokeObjectURLSpy.mockImplementation(() => undefined);

    const message = createMessage({
      id: buildMessageId("m-rel"),
      continuation_source_message_id: buildMessageId("orig-id"),
      edited_source_message_id: buildMessageId("edit-src"),
    });

    const { result } = renderHook(() => useChatExport());

    await act(async () => {
      await result.current.exportChat([message], null, "Rel ID Test");
    });

    const body = await readBlobText(capturedBlob);
    const parsed = JSON.parse(body);

    expect(parsed.messages[0]).toMatchObject({
      continuation_source_message_id: buildMessageId("orig-id"),
      edited_source_message_id: buildMessageId("edit-src"),
    });
  });
});
