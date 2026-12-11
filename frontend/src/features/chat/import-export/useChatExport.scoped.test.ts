import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import { AUTH_STATUS, CHAT_EXPORT_SCOPE } from "@/types/api/contracts.gen";
import type { Message } from "@/types/chat";
import { useChatExport } from "./useChatExport";

const mockUseUserSetting = vi.fn();
const mockUseAuth = vi.fn();
const mockUpdateSetting = vi.fn();
const mockNotify = vi.fn();
const mockExportChatSession = vi.fn();
const mockExportChatSessionToml = vi.fn();
const mockExportChatSessionZip = vi.fn();
const mockExportTemporaryChat = vi.fn();
const mockGetChatHistory = vi.fn();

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
    exportTemporaryChat: (...args: unknown[]) => mockExportTemporaryChat(...args),
    getChatHistory: (...args: unknown[]) => mockGetChatHistory(...args),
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

describe("useChatExport scoped downloads", () => {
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
    mockExportTemporaryChat.mockReset();
    mockGetChatHistory.mockReset();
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
        if (tagName.toLowerCase() === "a" && element instanceof HTMLAnchorElement) createdAnchor = element;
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

  it("projects persisted exports to the selected active path", async () => {
    let capturedBlob: Blob | null = null;
    createObjectURLSpy.mockImplementation((value: Blob | MediaSource) => {
      if (value instanceof Blob) capturedBlob = value;
      return "blob:active-path";
    });
    revokeObjectURLSpy.mockImplementation(() => undefined);
    mockUseUserSetting.mockReturnValue({
      setting: {
        settings: {
          chat: { export: { chat_export_format: "json", chat_export_scope: CHAT_EXPORT_SCOPE.ACTIVE_PATH } },
        },
      },
    });
    const root = createMessage({ id: buildMessageId("export-root"), parent_chat_message_id: null });
    const sibling = createMessage({ id: buildMessageId("export-sibling"), parent_chat_message_id: root.id });
    const branch = createMessage({ id: buildMessageId("export-branch"), parent_chat_message_id: root.id });
    const leaf = createMessage({ id: buildMessageId("export-leaf"), parent_chat_message_id: branch.id });
    mockExportChatSession.mockResolvedValue({
      export_info: { format_version: "5.0", exported_at: "2024-01-01T00:00:00.000Z" },
      session: { id: buildSessionId("session-1"), title: "Session", user_id: null, revision: 1 },
      messages: [root, sibling, branch, leaf],
      workflow_execution_history: { entries: [], next_cursor: null },
    });

    const { result } = renderHook(() => useChatExport());
    await act(async () => {
      await result.current.exportChat([root, sibling, branch, leaf], buildSessionId("session-1"), null, leaf.id);
    });

    const parsed = JSON.parse(await readBlobText(capturedBlob));
    expect(parsed.messages.map(({ id }: { id: string }) => id)).toEqual([root.id, branch.id, leaf.id]);
  });

  it("applies active-path projection to temporary exports and fails closed without an active ID", async () => {
    let capturedBlob: Blob | null = null;
    createObjectURLSpy.mockImplementation((value: Blob | MediaSource) => {
      if (value instanceof Blob) capturedBlob = value;
      return "blob:temp-active-path";
    });
    revokeObjectURLSpy.mockImplementation(() => undefined);
    mockUseUserSetting.mockReturnValue({
      setting: {
        settings: {
          chat: { export: { chat_export_format: "json", chat_export_scope: CHAT_EXPORT_SCOPE.ACTIVE_PATH } },
        },
      },
    });
    const root = createMessage({ id: buildMessageId("temp-root") });
    const sibling = createMessage({ id: buildMessageId("temp-sibling"), parent_chat_message_id: root.id });
    const leaf = createMessage({ id: buildMessageId("temp-leaf"), parent_chat_message_id: root.id });
    mockExportTemporaryChat.mockResolvedValue({
      blob: new Blob(["server-json"]),
      mimeType: "application/json",
      skippedMediaCount: 0,
    });
    const { result } = renderHook(() => useChatExport());

    await act(async () => {
      await result.current.exportChat([root, sibling, leaf], null, "Temp", leaf.id);
    });
    expect(mockExportTemporaryChat).toHaveBeenCalledWith(
      {
        session_title: "Temp",
        messages: [
          {
            id: root.id,
            parent_chat_message_id: null,
            created_at: root.created_at,
            role: root.role,
            parts: root.parts,
            generation_request: null,
            generation_result: null,
            generation_telemetry: null,
            continuation_source_message_id: null,
            edited_source_message_id: null,
          },
          {
            id: leaf.id,
            parent_chat_message_id: root.id,
            created_at: leaf.created_at,
            role: leaf.role,
            parts: leaf.parts,
            generation_request: null,
            generation_result: null,
            generation_telemetry: null,
            continuation_source_message_id: null,
            edited_source_message_id: null,
          },
        ],
      },
      "json",
      false,
    );
    expect(capturedBlob).not.toBeNull();

    capturedBlob = null;
    await expect(
      act(async () => {
        await result.current.exportChat([root, sibling, leaf], null, "Temp", null);
      }),
    ).rejects.toThrow("Active export path requires a selected message");
    expect(capturedBlob).toBeNull();
    expect(mockExportTemporaryChat).toHaveBeenCalledOnce();
    expect(result.current.isExporting).toBe(false);
  });

  it("downloads a ZIP archive when include-media is enabled for a persisted session", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2025-01-01T00:00:00.987Z"));
    mockUseUserSetting.mockReturnValue({
      setting: {
        settings: {
          chat: {
            export: {
              chat_export_format: "json",
              chat_export_scope: CHAT_EXPORT_SCOPE.FULL_TREE,
              chat_export_include_media: true,
            },
          },
        },
      },
    });
    let capturedBlob: Blob | null = null;
    createObjectURLSpy.mockImplementation((value: Blob | MediaSource) => {
      if (value instanceof Blob) capturedBlob = value;
      return "blob:zip";
    });
    revokeObjectURLSpy.mockImplementation(() => undefined);
    const zipBlob = new Blob(["zip-bytes"]);
    mockExportChatSessionZip.mockResolvedValue({ blob: zipBlob, skippedMediaCount: 0 });

    const { result } = renderHook(() => useChatExport());
    await act(async () => {
      await result.current.exportChat([createMessage()], buildSessionId("session-1"));
    });

    expect(mockExportChatSessionZip).toHaveBeenCalledWith(buildSessionId("session-1"), "json", null);
    expect(mockExportChatSession).not.toHaveBeenCalled();
    expect(createdAnchor?.download).toBe("chat-export-2025-01-01T00-00-00.zip");
    await expect(readBlobText(capturedBlob)).resolves.toBe("zip-bytes");
  });

  it("downloads a JSON-only ZIP with a media warning without a persisted session", async () => {
    mockUseAuth.mockReturnValue({ authStatus: AUTH_STATUS.EXPIRED });
    mockUseUserSetting.mockReturnValue({
      setting: { settings: { chat: { export: { chat_export_format: "json", chat_export_include_media: true } } } },
    });
    let capturedBlob: Blob | null = null;
    createObjectURLSpy.mockImplementation((value: Blob | MediaSource) => {
      if (value instanceof Blob) capturedBlob = value;
      return "blob:zip-fallback";
    });
    revokeObjectURLSpy.mockImplementation(() => undefined);

    const { result } = renderHook(() => useChatExport());
    await act(async () => {
      await result.current.exportChat([createMessage()], null, "Unsaved chat");
    });

    expect(mockExportChatSessionZip).not.toHaveBeenCalled();
    expect(mockNotify).toHaveBeenCalledWith(
      expect.objectContaining({
        level: "warning",
        message: "The server export is unavailable; downloading a ZIP with JSON only.",
      }),
    );
    expect(createdAnchor?.download ?? "").toMatch(/\.zip$/);
    expect(capturedBlob).not.toBeNull();
    expect(capturedBlob!.type).toBe("application/zip");
  });

  it("passes the active leaf to ZIP export when active-path scope is selected", async () => {
    const root = createMessage({ id: buildMessageId("zip-root"), parent_chat_message_id: null });
    const leaf = createMessage({ id: buildMessageId("zip-leaf"), parent_chat_message_id: root.id });
    mockUseUserSetting.mockReturnValue({
      setting: {
        settings: {
          chat: {
            export: {
              chat_export_format: "json",
              chat_export_scope: CHAT_EXPORT_SCOPE.ACTIVE_PATH,
              chat_export_include_media: true,
            },
          },
        },
      },
    });
    mockExportChatSessionZip.mockResolvedValue({ blob: new Blob(["zip-bytes"]), skippedMediaCount: 0 });

    const { result } = renderHook(() => useChatExport());
    await act(async () => {
      await result.current.exportChat([root, leaf], buildSessionId("session-1"), null, leaf.id);
    });

    expect(mockExportChatSessionZip).toHaveBeenCalledWith(buildSessionId("session-1"), "json", leaf.id);
  });

  it("resolves the settled runtime selected leaf before a History-style persisted export", async () => {
    const sessionId = buildSessionId("history-session");
    const selectedLeaf = buildMessageId("history-leaf");
    mockUseUserSetting.mockReturnValue({
      setting: {
        settings: {
          chat: {
            export: {
              chat_export_format: "json",
              chat_export_scope: CHAT_EXPORT_SCOPE.ACTIVE_PATH,
              chat_export_include_media: true,
            },
          },
        },
      },
    });
    mockGetChatHistory.mockResolvedValue({
      runtime_history: {
        status: "settled",
        selection: { kind: "selected-leaf", message_id: selectedLeaf },
      },
    });
    mockExportChatSessionZip.mockResolvedValue({ blob: new Blob(["zip-bytes"]), skippedMediaCount: 2 });

    const { result } = renderHook(() => useChatExport());
    await act(async () => {
      await expect(result.current.exportPersistedChatSession(sessionId)).resolves.toBe(2);
    });

    expect(mockGetChatHistory).toHaveBeenCalledWith(sessionId);
    expect(mockExportChatSessionZip).toHaveBeenCalledWith(sessionId, "json", selectedLeaf);
  });

  it("fails closed without starting an export when runtime selection is empty", async () => {
    const sessionId = buildSessionId("history-empty-selection");
    mockUseUserSetting.mockReturnValue({
      setting: {
        settings: {
          chat: {
            export: {
              chat_export_format: "json",
              chat_export_scope: CHAT_EXPORT_SCOPE.ACTIVE_PATH,
            },
          },
        },
      },
    });
    mockGetChatHistory.mockResolvedValue({
      runtime_history: {
        status: "settled",
        selection: { kind: "empty" },
      },
    });

    const { result } = renderHook(() => useChatExport());
    await act(async () => {
      await expect(result.current.exportPersistedChatSession(sessionId)).rejects.toThrow(
        "Active export path requires a settled selected message",
      );
    });

    expect(mockExportChatSession).not.toHaveBeenCalled();
    expect(mockExportChatSessionToml).not.toHaveBeenCalled();
    expect(mockExportChatSessionZip).not.toHaveBeenCalled();
    expect(result.current.isExporting).toBe(false);
  });

  it("warns when the ZIP response reports skipped media", async () => {
    mockUseUserSetting.mockReturnValue({
      setting: { settings: { chat: { export: { chat_export_format: "json", chat_export_include_media: true } } } },
    });
    mockExportChatSessionZip.mockResolvedValue({ blob: new Blob(["zip-bytes"]), skippedMediaCount: 1 });

    const { result } = renderHook(() => useChatExport());
    await act(async () => {
      await result.current.exportChat([createMessage()], buildSessionId("session-1"));
    });

    expect(mockNotify).toHaveBeenCalledWith(
      expect.objectContaining({
        level: "warning",
        message: "Some media files were not included in the export.",
      }),
    );
  });

  it("updates setting when include-media is changed", async () => {
    const { result } = renderHook(() => useChatExport());
    await act(async () => {
      await result.current.handleIncludeMediaChange(true);
    });
    expect(mockUpdateSetting).toHaveBeenCalledWith({
      export: {
        chat_export_format: "json",
        chat_export_scope: CHAT_EXPORT_SCOPE.FULL_TREE,
        chat_export_include_media: true,
      },
    });
  });

  it("prevents a second export while the first export is in flight", async () => {
    let resolveExport: ((value: unknown) => void) | undefined;
    mockExportChatSession.mockReturnValue(
      new Promise((resolve) => {
        resolveExport = resolve;
      }),
    );
    const { result } = renderHook(() => useChatExport());
    let firstExport = Promise.resolve();
    let secondExport = Promise.resolve();
    act(() => {
      firstExport = result.current.exportChat([createMessage()], buildSessionId("session-1"));
      secondExport = result.current.exportChat([createMessage()], buildSessionId("session-1"));
    });

    expect(result.current.isExporting).toBe(true);
    await act(async () => {
      resolveExport?.({
        export_info: { format_version: "5.0", exported_at: "2024-01-01T00:00:00.000Z" },
        session: { id: buildSessionId("session-1"), title: "Session", user_id: null, revision: 1 },
        messages: [createMessage()],
        workflow_execution_history: { entries: [], next_cursor: null },
      });
      await firstExport;
      await secondExport;
    });

    expect(mockExportChatSession).toHaveBeenCalledOnce();
    expect(result.current.isExporting).toBe(false);
  });

  it("skips work if there are no messages", async () => {
    const { result } = renderHook(() => useChatExport());
    await act(async () => {
      await result.current.exportChat([], null);
    });
    expect(mockExportChatSession).not.toHaveBeenCalled();
    expect(createdAnchor).toBeNull();
  });
});
