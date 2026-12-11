import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { UploadedAudio } from "@/features/chat/services/audioAttachmentService";
import { uploadAudio } from "@/features/chat/services/audioAttachmentService";
import { buildMediaAssetId } from "@/test/utils/semantic-type-builders";
import { trustedClientAttachmentId } from "@/types/local-ids";
import { trustedByteSize } from "@/types/semantic-types.gen";
import type { AttachedAudio } from "./useAudioAttachment.types";
import type { ComposerAttachment } from "./useComposerAttachments.types";
import { useComposerAudioUpload } from "./useComposerAudioUpload";

vi.mock("@/features/chat/services/audioAttachmentService", () => ({
  uploadAudio: vi.fn(),
}));

const OLD_KEY = buildMediaAssetId("11111111-1111-4111-8111-111111111111");
const NEW_KEY = buildMediaAssetId("22222222-2222-4222-8222-222222222222");
const UPLOAD_ID = buildMediaAssetId("33333333-3333-4333-8333-333333333333");
const CLIENT_ID = trustedClientAttachmentId("audio-1");
const PREVIEW_URL = "blob:audio-preview";
const EXPIRES_AT = new Date(Date.now() + 60 * 60 * 1000).toISOString();

const audioItem = (overrides: Partial<AttachedAudio> = {}): AttachedAudio => ({
  clientId: CLIENT_ID,
  name: "voice.wav",
  previewUrl: PREVIEW_URL,
  blob: new Blob(["raw"], { type: "audio/wav" }),
  originalSizeBytes: trustedByteSize(3),
  mimeType: "audio/wav",
  format: "wav",
  pendingKey: null,
  uploadId: null,
  expiresAt: null,
  state: "uploading",
  error: null,
  errorCode: null,
  failureKind: null,
  retryable: false,
  ...overrides,
});

const entry = (item: AttachedAudio): ComposerAttachment => ({ kind: "audio", clientId: item.clientId, item });

const uploadedAudio = (overrides: Partial<UploadedAudio> = {}): UploadedAudio => ({
  uploadId: UPLOAD_ID,
  pendingKey: NEW_KEY,
  expiresAt: EXPIRES_AT,
  blob: new Blob(["converted"], { type: "audio/wav" }),
  mimeType: "audio/wav",
  format: "wav",
  ...overrides,
});

const setup = (initial: ComposerAttachment[]) => {
  const attachmentsRef = { current: initial };
  const updateAttachments = vi.fn((update: (current: ComposerAttachment[]) => ComposerAttachment[]) => {
    attachmentsRef.current = update(attachmentsRef.current);
  });
  const deletePendingKeys = vi.fn(async () => {});
  const { result } = renderHook(() => useComposerAudioUpload({ attachmentsRef, updateAttachments, deletePendingKeys }));
  const currentItem = (): AttachedAudio | undefined => {
    const found = attachmentsRef.current.find((candidate) => candidate.kind === "audio");
    return found?.kind === "audio" ? found.item : undefined;
  };
  return { result, attachmentsRef, updateAttachments, deletePendingKeys, currentItem };
};

const deferred = <T>() => {
  let resolve!: (value: T) => void;
  let reject!: (reason: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
};

describe("useComposerAudioUpload", () => {
  let revokeSpy: ReturnType<typeof vi.spyOn>;

  beforeEach(() => {
    vi.mocked(uploadAudio).mockReset();
    revokeSpy = vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
  });

  afterEach(() => {
    revokeSpy.mockRestore();
  });

  describe("upload success", () => {
    it("marks the attachment uploaded with the new pending key and does not delete when there was no old key", async () => {
      const item = audioItem();
      const { result, currentItem, deletePendingKeys } = setup([entry(item)]);
      vi.mocked(uploadAudio).mockResolvedValueOnce(uploadedAudio());

      await act(() => result.current.uploadAudioAttachment(item));

      expect(currentItem()).toMatchObject({
        state: "uploaded",
        pendingKey: NEW_KEY,
        uploadId: UPLOAD_ID,
        expiresAt: EXPIRES_AT,
        error: null,
        errorCode: null,
        failureKind: null,
        retryable: false,
      });
      expect(deletePendingKeys).not.toHaveBeenCalled();
    });

    it("deletes the old pending key when it differs from the new one", async () => {
      const item = audioItem({ pendingKey: OLD_KEY });
      const { result, currentItem, deletePendingKeys } = setup([entry(item)]);
      vi.mocked(uploadAudio).mockResolvedValueOnce(uploadedAudio());

      await act(() => result.current.uploadAudioAttachment(item));

      expect(currentItem()?.pendingKey).toBe(NEW_KEY);
      expect(deletePendingKeys).toHaveBeenCalledTimes(1);
      expect(deletePendingKeys).toHaveBeenCalledWith([OLD_KEY]);
    });

    it("keeps the pending key and skips deletion when the old and new keys are identical", async () => {
      const item = audioItem({ pendingKey: NEW_KEY });
      const { result, currentItem, deletePendingKeys } = setup([entry(item)]);
      vi.mocked(uploadAudio).mockResolvedValueOnce(uploadedAudio());

      await act(() => result.current.uploadAudioAttachment(item));

      expect(currentItem()).toMatchObject({ state: "uploaded", pendingKey: NEW_KEY });
      expect(deletePendingKeys).not.toHaveBeenCalled();
    });
  });

  describe("upload failure", () => {
    it("records a retryable network failure", async () => {
      const item = audioItem();
      const { result, currentItem, deletePendingKeys } = setup([entry(item)]);
      vi.mocked(uploadAudio).mockRejectedValueOnce(new TypeError("Failed to fetch"));

      await act(() => result.current.uploadAudioAttachment(item));

      expect(currentItem()).toMatchObject({
        state: "failed",
        failureKind: "network",
        retryable: true,
        error: "Failed to fetch",
      });
      expect(deletePendingKeys).not.toHaveBeenCalled();
    });

    it("records a non-retryable client failure", async () => {
      const item = audioItem();
      const { result, currentItem } = setup([entry(item)]);
      vi.mocked(uploadAudio).mockRejectedValueOnce(new Error("Unsupported audio MIME type"));

      await act(() => result.current.uploadAudioAttachment(item));

      expect(currentItem()).toMatchObject({
        state: "failed",
        failureKind: "client",
        retryable: false,
        error: "Unsupported audio MIME type",
      });
    });

    it("does not treat an abort-shaped error as a failure", async () => {
      const item = audioItem();
      const { result, currentItem, updateAttachments } = setup([entry(item)]);
      vi.mocked(uploadAudio).mockRejectedValueOnce(new DOMException("aborted", "AbortError"));

      await act(() => result.current.uploadAudioAttachment(item));

      expect(currentItem()?.state).toBe("uploading");
      expect(updateAttachments).not.toHaveBeenCalled();
    });

    it("ignores a rejection that arrives after the upload was aborted by removal", async () => {
      const item = audioItem();
      const { result, attachmentsRef, updateAttachments } = setup([entry(item)]);
      const pending = deferred<UploadedAudio>();
      vi.mocked(uploadAudio).mockReturnValueOnce(pending.promise);

      let upload!: Promise<void>;
      act(() => {
        upload = result.current.uploadAudioAttachment(item);
      });
      act(() => result.current.removeAudio(CLIENT_ID));
      updateAttachments.mockClear();
      await act(async () => {
        pending.reject(new Error("late failure"));
        await upload;
      });

      expect(attachmentsRef.current).toEqual([]);
      expect(updateAttachments).not.toHaveBeenCalled();
    });
  });

  describe("retry", () => {
    it("re-uploads a failed retryable attachment and marks it uploaded", async () => {
      const item = audioItem({ state: "failed", error: "boom", failureKind: "network", retryable: true });
      const { result, currentItem } = setup([entry(item)]);
      vi.mocked(uploadAudio).mockResolvedValueOnce(uploadedAudio());

      await act(() => result.current.retryAudioUpload(CLIENT_ID));

      expect(uploadAudio).toHaveBeenCalledTimes(1);
      expect(uploadAudio).toHaveBeenCalledWith(item.blob, "audio/wav", { signal: expect.any(AbortSignal) });
      expect(currentItem()).toMatchObject({ state: "uploaded", pendingKey: NEW_KEY, error: null, failureKind: null });
    });

    it("moves a retried attachment back to uploading while the upload is in flight", async () => {
      const item = audioItem({ state: "failed", error: "boom", failureKind: "network", retryable: true });
      const { result, currentItem } = setup([entry(item)]);
      const pending = deferred<UploadedAudio>();
      vi.mocked(uploadAudio).mockReturnValueOnce(pending.promise);

      let retry!: Promise<void>;
      act(() => {
        retry = result.current.retryAudioUpload(CLIENT_ID);
      });

      expect(currentItem()).toMatchObject({ state: "uploading", error: null, failureKind: null, retryable: false });
      await act(async () => {
        pending.resolve(uploadedAudio());
        await retry;
      });
      expect(currentItem()?.state).toBe("uploaded");
    });

    it.each([
      ["failed but not retryable", audioItem({ state: "failed", failureKind: "client", retryable: false })],
      ["uploading", audioItem({ state: "uploading" })],
      ["uploaded", audioItem({ state: "uploaded", pendingKey: OLD_KEY })],
    ])("does nothing when the attachment is %s", async (_label, item) => {
      const { result, attachmentsRef, updateAttachments } = setup([entry(item)]);
      const before = attachmentsRef.current;

      await act(() => result.current.retryAudioUpload(CLIENT_ID));

      expect(uploadAudio).not.toHaveBeenCalled();
      expect(updateAttachments).not.toHaveBeenCalled();
      expect(attachmentsRef.current).toBe(before);
    });

    it("does nothing for an unknown client id", async () => {
      const { result, updateAttachments } = setup([]);

      await act(() => result.current.retryAudioUpload(CLIENT_ID));

      expect(uploadAudio).not.toHaveBeenCalled();
      expect(updateAttachments).not.toHaveBeenCalled();
    });
  });

  describe("removeAudio", () => {
    it("aborts the in-flight upload, revokes the preview URL, and deletes the pending key", () => {
      const item = audioItem({ pendingKey: OLD_KEY });
      const { result, attachmentsRef, deletePendingKeys } = setup([entry(item)]);
      const pending = deferred<UploadedAudio>();
      let uploadSignal: AbortSignal | undefined;
      vi.mocked(uploadAudio).mockImplementationOnce((_source, _mimeType, options) => {
        uploadSignal = options?.signal;
        return pending.promise;
      });

      act(() => {
        void result.current.uploadAudioAttachment(item);
      });
      expect(uploadSignal?.aborted).toBe(false);

      act(() => result.current.removeAudio(CLIENT_ID));

      expect(uploadSignal?.aborted).toBe(true);
      expect(revokeSpy).toHaveBeenCalledWith(PREVIEW_URL);
      expect(deletePendingKeys).toHaveBeenCalledWith([OLD_KEY]);
      expect(attachmentsRef.current).toEqual([]);
    });

    it("revokes the preview URL without deleting when there is no pending key", () => {
      const { result, deletePendingKeys } = setup([entry(audioItem())]);

      act(() => result.current.removeAudio(CLIENT_ID));

      expect(revokeSpy).toHaveBeenCalledWith(PREVIEW_URL);
      expect(deletePendingKeys).not.toHaveBeenCalled();
    });

    it("leaves other attachments untouched", () => {
      const other = audioItem({ clientId: trustedClientAttachmentId("audio-2"), previewUrl: "blob:other" });
      const { result, attachmentsRef } = setup([entry(audioItem()), entry(other)]);

      act(() => result.current.removeAudio(CLIENT_ID));

      expect(attachmentsRef.current).toEqual([entry(other)]);
      expect(revokeSpy).not.toHaveBeenCalledWith("blob:other");
    });
  });

  describe("stale completion", () => {
    it("deletes the new pending key and keeps state when the upload was removed before completing", async () => {
      const item = audioItem();
      const { result, attachmentsRef, deletePendingKeys } = setup([entry(item)]);
      const pending = deferred<UploadedAudio>();
      vi.mocked(uploadAudio).mockReturnValueOnce(pending.promise);

      let upload!: Promise<void>;
      act(() => {
        upload = result.current.uploadAudioAttachment(item);
      });
      act(() => result.current.removeAudio(CLIENT_ID));
      await act(async () => {
        pending.resolve(uploadedAudio());
        await upload;
      });

      expect(deletePendingKeys).toHaveBeenCalledTimes(1);
      expect(deletePendingKeys).toHaveBeenCalledWith([NEW_KEY]);
      expect(attachmentsRef.current).toEqual([]);
    });

    it("deletes the superseded upload's key when a newer upload replaced its controller", async () => {
      const item = audioItem();
      const { result, currentItem, deletePendingKeys } = setup([entry(item)]);
      const first = deferred<UploadedAudio>();
      const second = deferred<UploadedAudio>();
      vi.mocked(uploadAudio).mockReturnValueOnce(first.promise).mockReturnValueOnce(second.promise);
      const staleKey = buildMediaAssetId("44444444-4444-4444-8444-444444444444");

      let firstUpload!: Promise<void>;
      let secondUpload!: Promise<void>;
      act(() => {
        firstUpload = result.current.uploadAudioAttachment(item);
        secondUpload = result.current.uploadAudioAttachment(item);
      });
      await act(async () => {
        first.resolve(uploadedAudio({ pendingKey: staleKey }));
        await firstUpload;
      });

      expect(deletePendingKeys).toHaveBeenCalledWith([staleKey]);
      expect(currentItem()?.state).toBe("uploading");
      expect(currentItem()?.pendingKey).toBeNull();

      await act(async () => {
        second.resolve(uploadedAudio());
        await secondUpload;
      });
      expect(currentItem()).toMatchObject({ state: "uploaded", pendingKey: NEW_KEY });
      expect(deletePendingKeys).toHaveBeenCalledTimes(1);
    });

    it("deletes the new pending key and keeps state when the attachment is no longer uploading", async () => {
      const item = audioItem();
      const { result, attachmentsRef, deletePendingKeys } = setup([entry(item)]);
      const pending = deferred<UploadedAudio>();
      vi.mocked(uploadAudio).mockReturnValueOnce(pending.promise);

      let upload!: Promise<void>;
      act(() => {
        upload = result.current.uploadAudioAttachment(item);
      });
      const failed = entry(audioItem({ state: "failed", failureKind: "network", retryable: true }));
      attachmentsRef.current = [failed];
      await act(async () => {
        pending.resolve(uploadedAudio());
        await upload;
      });

      expect(deletePendingKeys).toHaveBeenCalledWith([NEW_KEY]);
      expect(attachmentsRef.current).toEqual([failed]);
    });
  });

  describe("dispose", () => {
    it("aborts in-flight uploads and revokes preview URLs without deleting pending keys", () => {
      const item = audioItem({ pendingKey: OLD_KEY });
      const { result, deletePendingKeys } = setup([entry(item)]);
      const pending = deferred<UploadedAudio>();
      let uploadSignal: AbortSignal | undefined;
      vi.mocked(uploadAudio).mockImplementationOnce((_source, _mimeType, options) => {
        uploadSignal = options?.signal;
        return pending.promise;
      });

      act(() => {
        void result.current.uploadAudioAttachment(item);
      });

      act(() => result.current.dispose());

      expect(uploadSignal?.aborted).toBe(true);
      expect(revokeSpy).toHaveBeenCalledWith(PREVIEW_URL);
      expect(deletePendingKeys).not.toHaveBeenCalled();
    });

    it("does not report a failure for an upload that rejects after dispose", async () => {
      const item = audioItem();
      const { result, currentItem, updateAttachments } = setup([entry(item)]);
      const pending = deferred<UploadedAudio>();
      vi.mocked(uploadAudio).mockReturnValueOnce(pending.promise);

      let upload!: Promise<void>;
      act(() => {
        upload = result.current.uploadAudioAttachment(item);
      });
      act(() => result.current.dispose());
      await act(async () => {
        pending.reject(new Error("late"));
        await upload;
      });

      expect(currentItem()?.state).toBe("uploading");
      expect(updateAttachments).not.toHaveBeenCalled();
    });
  });
});
