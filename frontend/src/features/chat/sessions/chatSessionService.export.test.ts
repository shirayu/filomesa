import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiClient } from "@/lib/api-client";
import { apiResponse } from "@/test/utils/api-response";
import { buildErrorId, buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import type { ChatPortableDocument, ChatSessionResponse } from "@/types/api/types.gen";
import { parseSessionRevision } from "@/types/semantic-types.gen";
import { chatSessionService } from "./chatSessionService";

const mockApiClient = vi.hoisted(() => ({ mock: true }));
vi.mock("@/lib/api-client", () => ({ apiClient: mockApiClient }));
vi.mock("@/types/api/sdk.gen", () => ({
  exportChatSessionApiSessionsSessionIdExportGet: vi.fn(),
  exportChatSessionZipApiSessionsSessionIdExportZipGet: vi.fn(),
  exportChatSessionsZipApiSessionsExportZipPost: vi.fn(),
  exportTemporaryChatApiSessionsExportTempPost: vi.fn(),
}));

import {
  exportChatSessionApiSessionsSessionIdExportGet,
  exportChatSessionsZipApiSessionsExportZipPost,
  exportChatSessionZipApiSessionsSessionIdExportZipGet,
  exportTemporaryChatApiSessionsExportTempPost,
} from "@/types/api/sdk.gen";
import { buildMessage } from "./chatSessionService.test-helpers";
import {
  classifyTemporaryChatExportSdkFailure,
  TEMPORARY_CHAT_EXPORT_DEADLINE_MS,
  TemporaryChatExportFailure,
} from "./temporaryChatExport";

const sessionMetadata = (sessionId: ReturnType<typeof buildSessionId>, revision: number): ChatSessionResponse => ({
  id: sessionId,
  user_id: buildUserId("user-1"),
  title: "Export",
  created_at: "2024-01-01T00:00:00Z",
  last_activity: "2024-01-01T00:00:00Z",
  revision: parseSessionRevision(revision),
});

const documentFor = (
  sessionId: ReturnType<typeof buildSessionId>,
  messages: ChatPortableDocument["messages"],
  revision = 3,
  exportedAt = "2026-07-26T00:00:00.000Z",
): ChatPortableDocument => ({
  export_info: { format_version: "5.0", exported_at: exportedAt },
  session: sessionMetadata(sessionId, revision),
  messages,
  total_count: messages.length,
  workflow_execution_history: { entries: [], next_cursor: null },
});

describe("chatSessionService exportChatSession", () => {
  beforeEach(() => vi.clearAllMocks());

  it("merges all export pages while retaining first-page metadata", async () => {
    const sessionId = buildSessionId("paged-export-session");
    const firstPage = documentFor(
      sessionId,
      Array.from({ length: 100 }, (_, index) => buildMessage({ id: `message-${index}` })),
    );
    const secondPage = documentFor(sessionId, [buildMessage({ id: "message-100" })], 3, "2026-07-27T00:00:00.000Z");
    vi.mocked(exportChatSessionApiSessionsSessionIdExportGet)
      .mockResolvedValueOnce(apiResponse(firstPage))
      .mockResolvedValueOnce(apiResponse(secondPage));

    const result = await chatSessionService.exportChatSession(sessionId);

    expect(result.messages.map(({ id }) => id)).toEqual([
      ...firstPage.messages.map(({ id }) => id),
      secondPage.messages[0]!.id,
    ]);
    expect(result.export_info).toEqual(firstPage.export_info);
    expect(exportChatSessionApiSessionsSessionIdExportGet).toHaveBeenNthCalledWith(2, {
      client: apiClient,
      path: { session_id: sessionId },
      query: { offset: 100, limit: 100, order: "asc" },
    });
  });

  it("fails when a later export page changes session revision", async () => {
    const sessionId = buildSessionId("drifting-export-session");
    const firstPage = documentFor(
      sessionId,
      Array.from({ length: 100 }, (_, index) => buildMessage({ id: `message-${index}` })),
    );
    const secondPage = documentFor(sessionId, [buildMessage({ id: "message-100" })], 4);
    vi.mocked(exportChatSessionApiSessionsSessionIdExportGet)
      .mockResolvedValueOnce(apiResponse(firstPage))
      .mockResolvedValueOnce(apiResponse(secondPage));

    await expect(chatSessionService.exportChatSession(sessionId)).rejects.toThrow(
      "Portable chat export changed during retrieval",
    );
  });

  it("rejects missing, empty, and duplicate export data", async () => {
    const sessionId = buildSessionId("invalid-export-session");
    vi.mocked(exportChatSessionApiSessionsSessionIdExportGet).mockResolvedValueOnce({
      data: undefined,
      error: {
        detail: null,
        error_id: buildErrorId(),
        error_code: "error.chat.general",
        category: "chat",
        workflow_error_policy: null,
      },
      request: new Request("https://example.com"),
      response: new Response(),
    });
    await expect(chatSessionService.exportChatSession(sessionId)).rejects.toThrow(
      "Portable chat export returned no document",
    );

    vi.mocked(exportChatSessionApiSessionsSessionIdExportGet).mockResolvedValueOnce(
      apiResponse(documentFor(sessionId, [])),
    );
    await expect(chatSessionService.exportChatSession(sessionId)).rejects.toThrow(
      "Portable chat export returned no messages",
    );

    const firstPage = documentFor(
      sessionId,
      Array.from({ length: 100 }, (_, index) => buildMessage({ id: `message-${index}` })),
    );
    const duplicatePage = documentFor(sessionId, [buildMessage({ id: "message-0" })]);
    vi.mocked(exportChatSessionApiSessionsSessionIdExportGet)
      .mockResolvedValueOnce(apiResponse(firstPage))
      .mockResolvedValueOnce(apiResponse(duplicatePage));
    await expect(chatSessionService.exportChatSession(sessionId)).rejects.toThrow(
      "Portable chat export returned duplicate message ID",
    );
  });
});

describe("chatSessionService exportChatSessionZip", () => {
  beforeEach(() => vi.clearAllMocks());

  it("returns the ZIP blob and skipped-media count from the response header", async () => {
    const sessionId = buildSessionId("zip-session");
    const blob = new Blob(["zip-bytes"]);
    vi.mocked(exportChatSessionZipApiSessionsSessionIdExportZipGet).mockResolvedValueOnce({
      data: blob,
      error: undefined,
      request: new Request("https://example.com"),
      response: new Response(null, { headers: { "X-Chat-Export-Skipped-Media-Count": "2" } }),
    });

    await expect(chatSessionService.exportChatSessionZip(sessionId, "json", null)).resolves.toEqual({
      blob,
      skippedMediaCount: 2,
    });
    expect(exportChatSessionZipApiSessionsSessionIdExportZipGet).toHaveBeenCalledWith({
      client: apiClient,
      path: { session_id: sessionId },
      query: { format: "json" },
      parseAs: "blob",
    });
  });

  it("passes active-path selection to the ZIP endpoint", async () => {
    const sessionId = buildSessionId("zip-active-session");
    const activeMessageId = buildMessageId("zip-active-message");
    vi.mocked(exportChatSessionZipApiSessionsSessionIdExportZipGet).mockResolvedValueOnce({
      data: new Blob(["zip-bytes"]),
      error: undefined,
      request: new Request("https://example.com"),
      response: new Response(),
    });

    await chatSessionService.exportChatSessionZip(sessionId, "toml", activeMessageId);

    expect(exportChatSessionZipApiSessionsSessionIdExportZipGet).toHaveBeenCalledWith({
      client: apiClient,
      path: { session_id: sessionId },
      query: { format: "toml", active_message_id: activeMessageId },
      parseAs: "blob",
    });
  });
});

describe("chatSessionService exportTemporaryChat", () => {
  beforeEach(() => vi.clearAllMocks());

  it("posts the generated temporary request with explicit format and media query and returns response metadata", async () => {
    const blob = new Blob(["zip-bytes"]);
    const request = {
      session_title: "Temporary title",
      messages: [
        {
          id: buildMessageId("temporary-message"),
          parent_chat_message_id: null,
          created_at: "2026-07-26T00:00:00.000Z",
          role: "user" as const,
          parts: [{ type: "text" as const, text: "hello" }],
        },
      ],
    };
    vi.mocked(exportTemporaryChatApiSessionsExportTempPost).mockResolvedValueOnce({
      data: blob,
      error: undefined,
      request: new Request("https://example.com"),
      response: new Response(null, {
        headers: {
          "Content-Type": "application/zip",
          "X-Chat-Export-Skipped-Media-Count": "3",
        },
      }),
    });

    await expect(chatSessionService.exportTemporaryChat(request, "toml", true)).resolves.toEqual({
      blob,
      mimeType: "application/zip",
      skippedMediaCount: 3,
    });
    expect(exportTemporaryChatApiSessionsExportTempPost).toHaveBeenCalledWith({
      client: apiClient,
      body: request,
      query: { format: "toml", include_media: true },
      parseAs: "blob",
      signal: expect.any(AbortSignal),
    });
  });

  it("aborts the request at the finite deadline and clears its timer", async () => {
    vi.useFakeTimers();
    vi.mocked(exportTemporaryChatApiSessionsExportTempPost).mockImplementationOnce(({ signal }) => {
      return new Promise<never>((_, reject) => {
        signal?.addEventListener("abort", () => reject(new DOMException("Aborted", "AbortError")), { once: true });
      });
    });

    const request = chatSessionService.exportTemporaryChat({ session_title: null, messages: [] }, "json", false);
    const settledRequest = request.then(
      (value) => ({ value }),
      (error: unknown) => ({ error }),
    );
    await vi.advanceTimersByTimeAsync(TEMPORARY_CHAT_EXPORT_DEADLINE_MS);

    const result = await settledRequest;
    if (!("error" in result)) throw new Error("Expected the temporary export request to reject");
    expect(result.error).toBeInstanceOf(TemporaryChatExportFailure);
    expect(result.error).toMatchObject({ kind: "deadline" });
    expect(exportTemporaryChatApiSessionsExportTempPost).toHaveBeenCalledWith(
      expect.objectContaining({ signal: expect.any(AbortSignal) }),
    );
    expect(vi.getTimerCount()).toBe(0);
    vi.useRealTimers();
  });

  it.each([408, 429, 500, 599])("preserves HTTP %s as a classified request failure", async (status) => {
    vi.mocked(exportTemporaryChatApiSessionsExportTempPost).mockResolvedValueOnce({
      data: undefined,
      error: undefined,
      request: new Request("https://example.com"),
      response: new Response(null, { status }),
    });

    await expect(
      chatSessionService.exportTemporaryChat({ session_title: null, messages: [] }, "json", false),
    ).rejects.toMatchObject({ kind: "http", status });
  });

  it("classifies only a network rejection without an HTTP response for local fallback", () => {
    expect(classifyTemporaryChatExportSdkFailure(new TypeError("Failed to fetch"), undefined, false)).toMatchObject({
      kind: "network",
    });
    expect(classifyTemporaryChatExportSdkFailure(new TypeError("Body is unusable"), 200, false)).toBeNull();
    expect(classifyTemporaryChatExportSdkFailure(new TypeError("Aborted"), undefined, true)).toMatchObject({
      kind: "deadline",
    });
  });

  it.each([
    ["fetch", new TypeError("Failed to fetch")],
    ["Blob body read", new TypeError("Network error while reading response body")],
  ])("converts a %s network rejection into a local-fallback failure", async (_source, error) => {
    vi.mocked(exportTemporaryChatApiSessionsExportTempPost).mockRejectedValueOnce(error);

    await expect(
      chatSessionService.exportTemporaryChat({ session_title: null, messages: [] }, "json", false),
    ).rejects.toMatchObject({ kind: "network" });
  });

  it("rejects a response with the wrong MIME type", async () => {
    const request = { session_title: null, messages: [] };
    vi.mocked(exportTemporaryChatApiSessionsExportTempPost).mockResolvedValueOnce({
      data: new Blob(["json-bytes"]),
      error: undefined,
      request: new Request("https://example.com"),
      response: new Response(null, { headers: { "Content-Type": "application/zip" } }),
    });

    await expect(chatSessionService.exportTemporaryChat(request, "json", false)).rejects.toThrow(
      "Temporary chat export returned an unexpected MIME type",
    );
  });
});

describe("chatSessionService exportChatSessionsZip", () => {
  beforeEach(() => vi.clearAllMocks());

  it("posts the selected session IDs and returns the ZIP blob", async () => {
    const sessionIds = [buildSessionId("zip-session-1"), buildSessionId("zip-session-2")];
    const blob = new Blob(["zip-bytes"]);
    vi.mocked(exportChatSessionsZipApiSessionsExportZipPost).mockResolvedValueOnce({
      data: blob,
      error: undefined,
      request: new Request("https://example.com"),
      response: new Response(null, { headers: { "X-Chat-Export-Skipped-Media-Count": "1" } }),
    });

    await expect(chatSessionService.exportChatSessionsZip(sessionIds)).resolves.toEqual({
      blob,
      skippedMediaCount: 1,
    });
    expect(exportChatSessionsZipApiSessionsExportZipPost).toHaveBeenCalledWith({
      client: apiClient,
      body: { session_ids: sessionIds },
      query: { format: "json" },
      parseAs: "blob",
    });
  });
});
