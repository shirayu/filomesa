import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { filesToAttachmentItems } from "@/features/chat/attachments/attachmentIngestion";
import { buildCookieValue, buildMediaAssetId, buildMessageId, buildPartId } from "@/test/utils/semantic-type-builders";
import { AUTH_CSRF_HEADER_NAME, MEDIA_ERROR_CODE, MEDIA_PENDING_DELETE_ENDPOINT } from "@/types/api/contracts.gen";
import type { Message, RenderableInputAudioPart } from "@/types/chat";
import { trustedAudioPartIdentity } from "@/types/semantic-types.gen";
import { useMessageEditAudioAttachments } from "../useMessageEditAudioAttachments";

const uploadAudio = vi.fn();
const deletePendingMedia = vi.fn().mockResolvedValue(undefined);

vi.mock("@/features/chat/services/audioAttachmentService", () => ({
  uploadAudio: (...args: unknown[]) => uploadAudio(...args),
}));

vi.mock("@/features/chat/services/imageAttachmentService", () => ({
  deletePendingMedia: (...args: unknown[]) => deletePendingMedia(...args),
}));

vi.mock("@/lib/cookies", () => ({
  cookieName: vi.fn((name: string) => name),
  readCsrfCookieValue: vi.fn().mockReturnValue(null),
}));

import { readCsrfCookieValue } from "@/lib/cookies";

const retained: RenderableInputAudioPart = {
  id: buildPartId("audio-1"),
  type: "input_audio",
  media_type: "audio/mpeg",
  media_asset_id: buildMediaAssetId("media-existing-asset-id"),
  format: "mp3",
  display_url: "/api/media/assets/media-existing-asset-id/content?representation=display",
  full_url: "/api/media/assets/media-existing-asset-id/content?representation=full",
  download_url: "/api/media/assets/media-existing-asset-id/content?representation=download",
};

const message: Message = {
  id: buildMessageId("message-1"),
  role: "user",
  parts: [{ type: "text", text: "hello" }, retained],
  created_at: "2026-01-01T00:00:00Z",
  session_id: null,
  user_id: null,
  parent_chat_message_id: null,
};

const uploaded = (key: string, source: Blob) => ({
  uploadId: `upload-${key}`,
  pendingKey: key,
  expiresAt: new Date(Date.now() + 600 * 1000).toISOString(),
  blob: source,
  mimeType: source.type,
  format: "mp3",
});

describe("useMessageEditAudioAttachments", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(readCsrfCookieValue).mockReturnValue(buildCookieValue("csrf-token-abc"));
    deletePendingMedia.mockResolvedValue(undefined);
    vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:preview");
    vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => undefined);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("seeds and removes retained audio without deleting storage", () => {
    const { result } = renderHook(() => useMessageEditAudioAttachments());

    act(() => result.current.actions.begin(message));
    expect(result.current.state.retainedAudioParts).toEqual([retained]);

    act(() => result.current.actions.removeRetained(trustedAudioPartIdentity(`id:${retained.id}`)));
    expect(result.current.state.retainedAudioParts).toEqual([]);
    expect(deletePendingMedia).not.toHaveBeenCalled();
  });

  it("deletes an uploaded pending audio when removed", async () => {
    uploadAudio.mockImplementation(async (blob: Blob) => uploaded("pending-1", blob));
    const { result } = renderHook(() => useMessageEditAudioAttachments());
    act(() => result.current.actions.begin({ ...message, parts: [] }));

    await act(async () => {
      await result.current.actions.ingest(
        filesToAttachmentItems([new File(["audio"], "one.mp3", { type: "audio/mpeg" })]),
      );
    });
    await waitFor(() => expect(result.current.state.isUploading).toBe(false));
    expect(result.current.state.pendingAudios[0]?.state).toBe("uploaded");

    act(() => result.current.actions.removePending(result.current.state.pendingAudios[0]!.clientId));
    expect(deletePendingMedia).toHaveBeenCalledWith(["pending-1"]);
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:preview");
  });

  it("rejects a second audio file once the per-message limit is reached", async () => {
    uploadAudio.mockImplementation(async (blob: Blob) => uploaded("pending-1", blob));
    const first = new File(["audio"], "one.mp3", { type: "audio/mpeg" });
    const second = new File(["audio"], "two.mp3", { type: "audio/mpeg" });
    const { result } = renderHook(() => useMessageEditAudioAttachments());
    act(() => result.current.actions.begin({ ...message, parts: [] }));

    let ingestionResult: Awaited<ReturnType<typeof result.current.actions.ingest>> | undefined;
    await act(async () => {
      ingestionResult = await result.current.actions.ingest(filesToAttachmentItems([first, second]));
    });

    expect(ingestionResult).toEqual({
      accepted: [{ file: first, mimeType: "audio/mpeg", format: "mp3" }],
      rejected: [{ item: { kind: "file", file: second }, reason: "max_count" }],
    });
    await waitFor(() => expect(result.current.state.isUploading).toBe(false));
    expect(result.current.state.pendingAudios).toHaveLength(1);
  });

  it("cleans an upload that completes after its item was removed", async () => {
    let resolveUpload!: (value: ReturnType<typeof uploaded>) => void;
    uploadAudio.mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveUpload = resolve;
        }),
    );
    const file = new File(["audio"], "one.mp3", { type: "audio/mpeg" });
    const { result } = renderHook(() => useMessageEditAudioAttachments());
    act(() => result.current.actions.begin({ ...message, parts: [] }));

    await act(async () => {
      await result.current.actions.ingest(filesToAttachmentItems([file]));
    });
    await waitFor(() => expect(result.current.state.pendingAudios).toHaveLength(1));
    act(() => result.current.actions.removePending(result.current.state.pendingAudios[0]!.clientId));
    resolveUpload(uploaded("late-key", file));
    await waitFor(() => expect(deletePendingMedia).toHaveBeenCalledWith(["late-key"]));

    expect(result.current.state.pendingAudios).toEqual([]);
  });

  it("reuploads from the retained blob with a new key after save failure", async () => {
    const file = new File(["audio"], "one.mp3", { type: "audio/mpeg" });
    uploadAudio
      .mockImplementationOnce(async () => uploaded("old-key", file))
      .mockImplementationOnce(async () => uploaded("new-key", file));
    const { result } = renderHook(() => useMessageEditAudioAttachments());
    act(() => result.current.actions.begin({ ...message, parts: [] }));
    await act(async () => {
      await result.current.actions.ingest(filesToAttachmentItems([file]));
    });
    await waitFor(() => expect(result.current.state.isUploading).toBe(false));

    await act(async () => result.current.actions.saveFailed());
    expect(deletePendingMedia).toHaveBeenCalledWith(["old-key"]);
    expect(result.current.state.pendingAudios[0]).toMatchObject({
      pendingKey: null,
      state: "needs_reupload",
    });

    const built: { current: RenderableInputAudioPart[] | null } = { current: null };
    await act(async () => {
      built.current = await result.current.actions.buildAudioParts();
    });
    expect(uploadAudio).toHaveBeenCalledTimes(2);
    expect(built.current?.[0]?.media_asset_id).toBe("new-key");
  });

  it("keeps retained audio representation URLs when building edit parts", async () => {
    const file = new File(["audio"], "one.mp3", { type: "audio/mpeg" });
    uploadAudio.mockImplementation(async () => uploaded("new-key", file));
    const { result } = renderHook(() => useMessageEditAudioAttachments());
    act(() => result.current.actions.begin(message));

    const built = await result.current.actions.buildAudioParts();

    expect(built?.[0]).toMatchObject({
      media_asset_id: buildMediaAssetId("media-existing-asset-id"),
      display_url: "/api/media/assets/media-existing-asset-id/content?representation=display",
    });
  });

  it("marks a client-side rejected upload as failed without retrying it", async () => {
    const file = new File(["audio"], "one.mp3", { type: "audio/mpeg" });
    uploadAudio.mockRejectedValueOnce(new Error("Upload unavailable"));
    const { result } = renderHook(() => useMessageEditAudioAttachments());
    act(() => result.current.actions.begin({ ...message, parts: [] }));

    await act(async () => {
      await result.current.actions.ingest(filesToAttachmentItems([file]));
    });
    await waitFor(() => expect(result.current.state.isUploading).toBe(false));

    expect(result.current.state.pendingAudios[0]).toMatchObject({
      state: "failed",
      error: "Upload unavailable",
      errorCode: null,
      failureKind: "client",
      retryable: false,
      pendingKey: null,
    });
    expect(result.current.state.canSave).toBe(false);
  });

  it("keeps non-retryable API edit upload failures blocked until removed", async () => {
    const file = new File(["audio"], "one.mp3", { type: "audio/mpeg" });
    uploadAudio.mockRejectedValueOnce({
      detail: "too large",
      error_code: MEDIA_ERROR_CODE.FILE_TOO_LARGE,
      category: "media",
      status: 413,
    });
    const { result } = renderHook(() => useMessageEditAudioAttachments());
    act(() => result.current.actions.begin({ ...message, parts: [] }));

    await act(async () => {
      await result.current.actions.ingest(filesToAttachmentItems([file]));
    });
    await waitFor(() => expect(result.current.state.isUploading).toBe(false));

    expect(result.current.state.pendingAudios[0]).toMatchObject({
      state: "failed",
      error: "too large",
      errorCode: MEDIA_ERROR_CODE.FILE_TOO_LARGE,
      failureKind: "api",
      retryable: false,
    });
    expect(result.current.state.canSave).toBe(false);
  });

  it("keeps promoted pending media after save success", async () => {
    const file = new File(["audio"], "one.mp3", { type: "audio/mpeg" });
    uploadAudio.mockImplementation(async () => uploaded("promoted-key", file));
    const { result } = renderHook(() => useMessageEditAudioAttachments());
    act(() => result.current.actions.begin({ ...message, parts: [] }));
    await act(async () => {
      await result.current.actions.ingest(filesToAttachmentItems([file]));
    });
    await waitFor(() => expect(result.current.state.isUploading).toBe(false));

    act(() => result.current.actions.saveSucceeded());

    expect(result.current.state.pendingAudios).toEqual([]);
    expect(deletePendingMedia).not.toHaveBeenCalled();
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:preview");
  });

  it("deletes only new pending media when a mixed draft is discarded after swapping the retained audio", async () => {
    const file = new File(["audio"], "one.mp3", { type: "audio/mpeg" });
    uploadAudio.mockImplementation(async () => uploaded("new-key", file));
    const { result } = renderHook(() => useMessageEditAudioAttachments());
    act(() => result.current.actions.begin(message));
    act(() => result.current.actions.removeRetained(trustedAudioPartIdentity(`id:${retained.id}`)));
    await act(async () => {
      await result.current.actions.ingest(filesToAttachmentItems([file]));
    });
    await waitFor(() => expect(result.current.state.isUploading).toBe(false));

    await act(async () => result.current.actions.discard());

    expect(deletePendingMedia).toHaveBeenCalledWith(["new-key"]);
    expect(result.current.state.retainedAudioParts).toEqual([]);
    expect(result.current.state.pendingAudios).toEqual([]);
  });

  it("uses keepalive cleanup for pending media on page unload", async () => {
    const fetchMock = vi
      .fn<(input: string, init: RequestInit) => Promise<Response>>()
      .mockResolvedValue(new Response());
    vi.stubGlobal("fetch", fetchMock);
    const file = new File(["audio"], "one.mp3", { type: "audio/mpeg" });
    uploadAudio.mockImplementation(async () => uploaded("11111111-1111-4111-8111-111111111111", file));
    const { result } = renderHook(() => useMessageEditAudioAttachments());
    act(() => result.current.actions.begin({ ...message, parts: [] }));
    await act(async () => {
      await result.current.actions.ingest(filesToAttachmentItems([file]));
    });
    await waitFor(() => expect(result.current.state.isUploading).toBe(false));

    act(() => window.dispatchEvent(new Event("beforeunload")));

    expect(fetchMock).toHaveBeenCalledOnce();
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toContain(MEDIA_PENDING_DELETE_ENDPOINT);
    expect(init.keepalive).toBe(true);
    expect(new Headers(init.headers).get(AUTH_CSRF_HEADER_NAME)).toBe("csrf-token-abc");
    expect(init.body).toContain("11111111-1111-4111-8111-111111111111");
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:preview");
  });

  it("does not let a stale edit upload update a replacement edit", async () => {
    let resolveUpload!: (value: ReturnType<typeof uploaded>) => void;
    uploadAudio.mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveUpload = resolve;
        }),
    );
    const file = new File(["audio"], "one.mp3", { type: "audio/mpeg" });
    const { result } = renderHook(() => useMessageEditAudioAttachments());
    act(() => result.current.actions.begin({ ...message, parts: [] }));
    await act(async () => {
      await result.current.actions.ingest(filesToAttachmentItems([file]));
    });
    await waitFor(() => expect(result.current.state.pendingAudios).toHaveLength(1));

    act(() => result.current.actions.begin({ ...message, id: buildMessageId("message-2") }));
    resolveUpload(uploaded("stale-key", file));
    await waitFor(() => expect(deletePendingMedia).toHaveBeenCalledWith(["stale-key"]));

    expect(result.current.state.pendingAudios).toEqual([]);
    expect(deletePendingMedia).toHaveBeenCalledWith(["stale-key"]);
  });
});
