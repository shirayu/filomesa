import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiClient } from "@/lib/api-client";
import { buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import { parsePartId, trustedDurationMilliseconds, trustedSessionRevision } from "@/types/semantic-types.gen";
import { getExpectedSessionRevision, resetChatSaveCoordinatorForTest } from "../sessions/chatSaveCoordinator";
import type { ImportedChatPortableDocument } from "./chatImportParser";
import { parseChatImportFile } from "./chatImportParser";
import type { ImportedChatMessage } from "./chatImportSchema";
import { PARENT_CHAT_MESSAGE_ID_MISSING } from "./chatImportSchema";
import { useChatImport } from "./useChatImport";

const mockNavigate = vi.fn();
const mockHandleError = vi.fn();
const sdkMocks = vi.hoisted(() => ({
  importChatSessionApiSessionsImportPost: vi.fn(),
}));
const { importChatSessionApiSessionsImportPost } = sdkMocks;

vi.mock("react-router", async () => {
  const actual = await vi.importActual<typeof import("react-router")>("react-router");
  return {
    ...actual,
    useNavigate: () => mockNavigate,
  };
});

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({ handleError: mockHandleError, handleSuccess: vi.fn() }),
}));

const mockApiClient = vi.hoisted(() => ({ mock: true }));
vi.mock("@/lib/api-client", () => ({ apiClient: mockApiClient }));

vi.mock("@/types/api/sdk.gen", () => sdkMocks);

// Polyfill File.prototype.text for test environment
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

const makeChatData = (): ImportedChatPortableDocument => ({
  export_info: { format_version: "2.0", exported_at: "2023-01-01T00:00:00.000Z" },
  session: {
    id: buildSessionId("old"),
    title: "Old Chat",
    user_id: buildUserId("user-1"),
    created_at: "2023-01-01T00:00:00.000Z",
    last_activity: "2023-01-01T00:00:00.000Z",
    revision: trustedSessionRevision(1),
  },
  messages: [
    {
      id: buildMessageId("m1"),
      role: "user",
      parts: [{ id: parsePartId("00000000-0000-4000-8000-000000000101"), type: "text", text: "Hello" }],
      session_id: buildSessionId("old"),
      user_id: buildUserId("user-1"),
      parent_chat_message_id: null,
      created_at: "2023-01-01T00:00:00.000Z",
    },
    {
      id: buildMessageId("m2"),
      role: "assistant",
      parts: [
        { id: parsePartId("00000000-0000-4000-8000-000000000102"), type: "text", text: "Answer" },
        { id: parsePartId("00000000-0000-4000-8000-000000000103"), type: "reasoning", thinking: "Imported reasoning" },
      ],
      session_id: buildSessionId("old"),
      user_id: buildUserId("user-1"),
      parent_chat_message_id: buildMessageId("m1"),
      created_at: "2023-01-01T00:01:00.000Z",
      generation_request: { model: "gpt-4" },
    },
  ],
  workflow_execution_history: {
    entries: [],
    next_cursor: null,
  },
});

const TOML_CHAT_DOCUMENT = [
  "messages = []",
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

describe("useChatImport", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    resetChatSaveCoordinatorForTest();
  });

  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={new QueryClient()}>{children}</QueryClientProvider>
  );

  it("calls save with client and navigates to the new session", async () => {
    importChatSessionApiSessionsImportPost.mockResolvedValue({
      data: { session: { id: buildSessionId("new-session") } },
      error: null,
    });

    const { result } = renderHook(() => useChatImport(), { wrapper });

    await act(async () => {
      await result.current.handleImportFromData(makeChatData());
    });

    expect(importChatSessionApiSessionsImportPost).toHaveBeenCalledWith({
      client: apiClient,
      body: {
        export_info: {
          format_version: "2.0",
          exported_at: "2023-01-01T00:00:00.000Z",
        },
        session: { title: "Old Chat" },
        messages: [
          {
            id: buildMessageId("m1"),
            parent_chat_message_id: null,
            created_at: "2023-01-01T00:00:00.000Z",
            role: "user",
            parts: [{ id: parsePartId("00000000-0000-4000-8000-000000000101"), type: "text", text: "Hello" }],
            generation_request: null,
            generation_result: null,
            generation_telemetry: null,
            continuation_source_message_id: null,
            edited_source_message_id: null,
          },
          {
            id: buildMessageId("m2"),
            parent_chat_message_id: buildMessageId("m1"),
            created_at: "2023-01-01T00:01:00.000Z",
            role: "assistant",
            parts: [
              { id: parsePartId("00000000-0000-4000-8000-000000000102"), type: "text", text: "Answer" },
              {
                id: parsePartId("00000000-0000-4000-8000-000000000103"),
                type: "reasoning",
                thinking: "Imported reasoning",
              },
            ],
            generation_request: { model: "gpt-4" },
            generation_result: null,
            generation_telemetry: null,
            continuation_source_message_id: null,
            edited_source_message_id: null,
          },
        ],
      },
    });
    expect(mockNavigate).toHaveBeenCalledWith(`/chat/${buildSessionId("new-session")}`);
    expect(mockHandleError).not.toHaveBeenCalled();
  });

  // m1 has no id in the raw import; m2's parent_chat_message_id is missing (not merely null), so it
  // must fall back to m1's newly materialized id rather than dangle on the real server-import path.
  it("server import: materializes a missing message id and remaps the sibling's parent reference", async () => {
    importChatSessionApiSessionsImportPost.mockResolvedValue({
      data: { session: { id: buildSessionId("new-session") } },
      error: null,
    });
    const data = makeChatData();
    data.messages = [
      { ...data.messages[0], id: null },
      { ...data.messages[1], parent_chat_message_id: PARENT_CHAT_MESSAGE_ID_MISSING },
    ] satisfies ImportedChatMessage[];

    const { result } = renderHook(() => useChatImport(), { wrapper });
    await act(async () => {
      await result.current.handleImportFromData(data);
    });

    const [savedFirst, savedSecond] = importChatSessionApiSessionsImportPost.mock.calls[0][0].body.messages;
    expect(savedFirst.id).not.toBeNull();
    expect(savedFirst.id).not.toBe(buildMessageId("m1"));
    expect(savedSecond.parent_chat_message_id).toBe(savedFirst.id);
  });

  it("commits the created session revision after import", async () => {
    importChatSessionApiSessionsImportPost.mockResolvedValue({
      data: { session: { id: buildSessionId("new-session"), revision: trustedSessionRevision(7) } },
      error: null,
    });

    const { result } = renderHook(() => useChatImport(), { wrapper });

    await act(async () => {
      await result.current.handleImportFromData(makeChatData());
    });

    expect(getExpectedSessionRevision(buildSessionId("new-session"))).toBe(7);
  });

  it("temporary destination loads messages and title without saving or navigating", async () => {
    const mockOnTempImport = vi.fn();
    const mockOnSuccess = vi.fn();

    const { result } = renderHook(() => useChatImport(mockOnSuccess, undefined, { destination: { kind: "temporary", load: mockOnTempImport } }), {
      wrapper,
    });

    await act(async () => {
      await result.current.handleImportFromData(makeChatData());
    });

    expect(importChatSessionApiSessionsImportPost).not.toHaveBeenCalled();
    expect(mockNavigate).not.toHaveBeenCalled();
    expect(mockOnTempImport).toHaveBeenCalledWith(
      expect.arrayContaining([
        expect.objectContaining({ id: buildMessageId("m1") }),
        expect.objectContaining({ id: buildMessageId("m2") }),
      ]),
      "Old Chat",
    );
    expect(mockOnSuccess).toHaveBeenCalledWith("Chat imported successfully");
    expect(mockHandleError).not.toHaveBeenCalled();
  });

  it("in temp mode: materializes only null message IDs before loading the tree", async () => {
    const mockOnTempImport = vi.fn();
    const data = makeChatData();
    data.messages = [{ ...data.messages[0], id: null }, data.messages[1]];

    const { result } = renderHook(() => useChatImport(undefined, undefined, { destination: { kind: "temporary", load: mockOnTempImport } }), {
      wrapper,
    });

    await act(async () => {
      await result.current.handleImportFromData(data);
    });

    const [messages] = mockOnTempImport.mock.calls[0];
    expect(messages[0].id).toEqual(expect.any(String));
    expect(messages[0].id).not.toBeNull();
    expect(messages[1].id).toBe(buildMessageId("m2"));
  });

  it.each([null, ""])("in temp mode: passes an explicit %j title replacement", async (title) => {
    const mockOnTempImport = vi.fn();
    const data = makeChatData();
    data.session.title = title;

    const { result } = renderHook(() => useChatImport(undefined, undefined, { destination: { kind: "temporary", load: mockOnTempImport } }), {
      wrapper,
    });

    await act(async () => {
      await result.current.handleImportFromData(data);
    });

    expect(mockOnTempImport).toHaveBeenCalledWith(expect.any(Array), title);
  });

  it("v2 JSON file import: save body contains parts derived from content", async () => {
    polyfillFileText();

    importChatSessionApiSessionsImportPost.mockResolvedValue({
      data: { session: { id: buildSessionId("new-session") } },
      error: null,
    });

    const v2Data = {
      export_info: { format_version: "2.0", exported_at: "2023-01-01T00:00:00.000Z" },
      session: {
        id: buildSessionId("old"),
        title: "V2 Chat",
        user_id: buildUserId("v2-user"),
        created_at: "2023-01-01T00:00:00.000Z",
        last_activity: "2023-01-01T00:00:00.000Z",
        revision: trustedSessionRevision(1),
      },
      messages: [
        {
          id: buildMessageId("v2-message"),
          role: "user",
          content: "Hello from v2",
          session_id: buildSessionId("old"),
          user_id: buildUserId("v2-user"),
          parent_chat_message_id: null,
          created_at: "2023-01-01T00:00:00.000Z",
        },
      ],
      workflow_execution_history: { entries: [], next_cursor: null },
    };
    const file = new File([JSON.stringify(v2Data)], "v2.json", { type: "application/json" });

    const { result } = renderHook(() => useChatImport(), { wrapper });

    await act(async () => {
      const data = await parseChatImportFile(file);
      await result.current.handleImportFromData(data);
    });

    const callBody = importChatSessionApiSessionsImportPost.mock.calls[0][0].body;
    expect(callBody.messages[0].parts).toEqual([{ type: "text", text: "Hello from v2" }]);
    expect(callBody.messages[0].continuation_source_message_id).toBeNull();
    expect(callBody.messages[0].edited_source_message_id).toBeNull();
  });

  it("normalizes invalid imported telemetry refs before calling save API", async () => {
    importChatSessionApiSessionsImportPost.mockResolvedValue({
      data: { session: { id: buildSessionId("new-session") } },
      error: null,
    });
    const consoleDebugSpy = vi.spyOn(console, "debug").mockImplementation(() => {});
    const answerPartId = parsePartId("00000000-0000-4000-8000-000000000801");
    const stalePartId = parsePartId("00000000-0000-4000-8000-000000000802");
    const data = makeChatData();
    data.messages = [
      {
        id: buildMessageId("m-telemetry"),
        role: "assistant",
        parts: [{ id: answerPartId, type: "text", text: "Imported answer" }],
        session_id: buildSessionId("old"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: null,
        created_at: "2023-01-01T00:00:00.000Z",
        generation_telemetry: {
          started_at: "2023-01-01T00:00:00.000Z",
          completed_at: "2023-01-01T00:00:01.000Z",
          time_to_first_token_ms: trustedDurationMilliseconds(10),
          part_telemetry: {
            [answerPartId]: { source: "answer" },
            [stalePartId]: { source: "stale" },
          },
          transition_telemetry: [
            { from_part_id: stalePartId, to_part_id: answerPartId, kind: "reasoning_to_answer" },
            { from_part_id: answerPartId, to_part_id: null, kind: "reasoning_to_answer" },
          ],
        },
      },
    ];

    const { result } = renderHook(() => useChatImport(), { wrapper });

    await act(async () => {
      await result.current.handleImportFromData(data);
    });

    const callBody = importChatSessionApiSessionsImportPost.mock.calls[0][0].body;
    expect(callBody.messages[0].generation_telemetry).toEqual({
      started_at: "2023-01-01T00:00:00.000Z",
      completed_at: "2023-01-01T00:00:01.000Z",
      time_to_first_token_ms: 10,
      part_telemetry: { [answerPartId]: { source: "answer" } },
      transition_telemetry: [{ from_part_id: answerPartId, to_part_id: null, kind: "reasoning_to_answer" }],
    });
    expect(mockHandleError).not.toHaveBeenCalled();
    expect(consoleDebugSpy).toHaveBeenCalledWith(
      "Dropped invalid generation telemetry references before saving chat message.",
      expect.objectContaining({ messageId: buildMessageId("m-telemetry"), droppedRefs: 2 }),
    );
    consoleDebugSpy.mockRestore();
  });

  it("handleImportFromData: calls handleError and rethrows when save API returns error", async () => {
    importChatSessionApiSessionsImportPost.mockResolvedValue({
      data: null,
      error: { detail: "server error" },
    });

    const { result } = renderHook(() => useChatImport(), { wrapper });

    await expect(
      act(async () => {
        await result.current.handleImportFromData(makeChatData());
      }),
    ).rejects.toThrow();

    expect(mockHandleError).toHaveBeenCalledWith(expect.any(Error), "Failed to import chat");
  });

  it("handleImportFromData: uses custom onError callback instead of default handler", async () => {
    importChatSessionApiSessionsImportPost.mockResolvedValue({
      data: null,
      error: { detail: "server error" },
    });

    const customOnError = vi.fn();
    const { result } = renderHook(() => useChatImport(undefined, customOnError), { wrapper });

    await expect(
      act(async () => {
        await result.current.handleImportFromData(makeChatData());
      }),
    ).rejects.toThrow();

    expect(customOnError).toHaveBeenCalledWith(expect.any(Error), "Failed to import chat");
    expect(mockHandleError).not.toHaveBeenCalled();
  });

  it("handleImportFromFile: reports a save failure only once", async () => {
    importChatSessionApiSessionsImportPost.mockResolvedValue({
      data: null,
      error: { detail: "server error" },
    });
    const file = new File([JSON.stringify(makeChatData())], "chat-export.json", { type: "application/json" });

    const { result } = renderHook(() => useChatImport(), { wrapper });

    await expect(
      act(async () => {
        await result.current.handleImportFromFile(file);
      }),
    ).rejects.toThrow();

    expect(mockHandleError).toHaveBeenCalledTimes(1);
    expect(mockHandleError).toHaveBeenCalledWith(expect.any(Error), "Failed to import chat");
  });

  it("handleImportFromFile: calls handleError and rethrows when parseChatImportFile fails", async () => {
    polyfillFileText();

    const invalidFile = new File(["not valid json at all {{{"], "bad.json", { type: "application/json" });

    const { result } = renderHook(() => useChatImport(), { wrapper });

    await expect(
      act(async () => {
        await result.current.handleImportFromFile(invalidFile);
      }),
    ).rejects.toThrow();

    expect(mockHandleError).toHaveBeenCalledWith(expect.anything(), "Failed to import chat");
  });

  it("v2 JSON file import loads normalized messages into the temporary destination", async () => {
    polyfillFileText();

    const mockOnTempImport = vi.fn();
    const v2Data = {
      export_info: { format_version: "2.0", exported_at: "2023-01-01T00:00:00.000Z" },
      session: {
        id: buildSessionId("old"),
        title: "V2 Chat",
        user_id: buildUserId("v2-user"),
        created_at: "2023-01-01T00:00:00.000Z",
        last_activity: "2023-01-01T00:00:00.000Z",
        revision: trustedSessionRevision(1),
      },
      messages: [
        {
          id: buildMessageId("v2-message"),
          role: "user",
          content: "Temp hello",
          session_id: buildSessionId("old"),
          user_id: buildUserId("v2-user"),
          parent_chat_message_id: null,
          created_at: "2023-01-01T00:00:00.000Z",
        },
      ],
      workflow_execution_history: { entries: [], next_cursor: null },
    };
    const file = new File([JSON.stringify(v2Data)], "v2.json", { type: "application/json" });

    const { result } = renderHook(() => useChatImport(undefined, undefined, { destination: { kind: "temporary", load: mockOnTempImport } }), {
      wrapper,
    });

    await act(async () => {
      const data = await parseChatImportFile(file);
      await result.current.handleImportFromData(data);
    });

    const [messages] = mockOnTempImport.mock.calls[0];
    expect(messages[0].parts).toEqual([{ type: "text", text: "Temp hello" }]);
  });

  it("TOML file import uses the same temporary destination", async () => {
    polyfillFileText();
    const loadTemporary = vi.fn();
    const file = new File(
      [TOML_CHAT_DOCUMENT],
      "chat-export.toml",
      { type: "application/toml" },
    );
    const { result } = renderHook(
      () => useChatImport(undefined, undefined, { destination: { kind: "temporary", load: loadTemporary } }),
      { wrapper },
    );

    await act(async () => {
      await result.current.handleImportFromFile(file);
    });

    expect(loadTemporary).toHaveBeenCalledWith([], "TOML Chat");
    expect(importChatSessionApiSessionsImportPost).not.toHaveBeenCalled();
    expect(mockNavigate).not.toHaveBeenCalled();
  });

  it("TOML file import uses the saved destination", async () => {
    polyfillFileText();
    importChatSessionApiSessionsImportPost.mockResolvedValue({
      data: { session: { id: buildSessionId("saved-toml-session") } },
      error: null,
    });
    const file = new File(
      [TOML_CHAT_DOCUMENT],
      "chat-export.toml",
      { type: "application/toml" },
    );
    const { result } = renderHook(
      () => useChatImport(undefined, undefined, { destination: { kind: "saved" } }),
      { wrapper },
    );

    await act(async () => {
      await result.current.handleImportFromFile(file);
    });

    expect(importChatSessionApiSessionsImportPost).toHaveBeenCalledOnce();
    expect(mockNavigate).toHaveBeenCalledWith(`/chat/${buildSessionId("saved-toml-session")}`);
  });
});
