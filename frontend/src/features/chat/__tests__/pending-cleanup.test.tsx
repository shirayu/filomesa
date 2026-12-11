/**
 * Pending media cleanup tests.
 * Verifies that pending delete API is called on image detach and Tempchat reset.
 */

import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { filesToAttachmentItems } from "@/features/chat/attachments/attachmentIngestion";
import { useImageAttachment } from "@/features/chat/hooks/useImageAttachment";
import { createMockMediaUploadResult, type MockMediaUploadSuccess } from "@/features/chat/test-utils";
import { buildMediaAssetId } from "@/test/utils/semantic-type-builders";
import { uploadMediaApiMediaUploadsPost } from "@/types/api/sdk.gen";

const PENDING_KEY = buildMediaAssetId("11111111-1111-4111-8111-111111111111");

const mockDeletePendingKeys = vi.fn();

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (k: string) => k }),
}));

vi.mock("@/types/api/sdk.gen", () => ({
  uploadMediaApiMediaUploadsPost: vi.fn(),
  deletePendingMediaApiMediaPendingDeletionsPost: vi.fn(),
}));

vi.mock("@/features/chat/hooks/usePendingMediaCleanup", () => ({
  usePendingMediaCleanup: () => ({
    deletePendingKeys: mockDeletePendingKeys,
    flushPendingDeleteKeys: vi.fn(),
  }),
}));

vi.mock("@/hooks/useTempChatReset", () => ({
  useTempChatReset: () => ({
    registerResetHandler: vi.fn().mockReturnValue(vi.fn()),
    triggerReset: vi.fn(),
  }),
}));

if (typeof window !== "undefined") {
  window.URL.createObjectURL = vi.fn().mockReturnValue("blob:mock-url");
  window.URL.revokeObjectURL = vi.fn();
}

let mockImageNaturalWidth = 640;
let mockImageNaturalHeight = 480;

class MockImage {
  onload: () => void = () => {};
  onerror: () => void = () => {};
  _src = "";
  get naturalWidth() {
    return mockImageNaturalWidth;
  }
  get naturalHeight() {
    return mockImageNaturalHeight;
  }
  get src() {
    return this._src;
  }
  set src(val: string) {
    this._src = val;
    setTimeout(() => this.onload(), 0);
  }
}

vi.stubGlobal("Image", MockImage);

describe("Pending media cleanup on image detach", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockImageNaturalWidth = 640;
    mockImageNaturalHeight = 480;
    vi.mocked(uploadMediaApiMediaUploadsPost).mockResolvedValue(createMockMediaUploadResult(PENDING_KEY));
  });

  it("calls deletePendingKeys with the uploaded key when removeImage is called", async () => {
    const { result } = renderHook(() => useImageAttachment({ client_image_resize_effective: false }));
    const file = new File(["img"], "photo.jpg", { type: "image/jpeg" });

    await act(async () => {
      await result.current.ingest(filesToAttachmentItems([file]));
    });

    await waitFor(() => expect(result.current.isUploading).toBe(false));

    const clientId = result.current.attachedImages[0].clientId;
    act(() => {
      result.current.removeImage(clientId);
    });

    expect(mockDeletePendingKeys).toHaveBeenCalledWith([PENDING_KEY]);
    expect(result.current.attachedImages).toHaveLength(0);
  });

  it("does not call deletePendingKeys when an image with no pendingKey is removed", async () => {
    // Simulate a case where upload is still in progress (pendingKey === null) by making
    // the upload never resolve during the test.  We add a file, wait for the uploading
    // state to appear, remove the item before the upload resolves, then verify no
    // delete API was called (nothing to delete yet).
    const { result } = renderHook(() => useImageAttachment({ client_image_resize_effective: false }));

    vi.mocked(uploadMediaApiMediaUploadsPost).mockReturnValue(new Promise<MockMediaUploadSuccess>(() => {}));

    const file = new File(["img"], "photo.jpg", { type: "image/jpeg" });
    await act(async () => {
      await result.current.ingest(filesToAttachmentItems([file]));
    });

    await waitFor(() => expect(result.current.attachedImages.length).toBe(1));
    expect(result.current.attachedImages[0].state).toBe("uploading");
    expect(result.current.attachedImages[0].pendingKey).toBeNull();

    act(() => {
      result.current.removeImage(result.current.attachedImages[0].clientId);
    });

    expect(mockDeletePendingKeys).not.toHaveBeenCalled();
  });

  it("deletes a late upload success after the image was removed in-flight", async () => {
    let resolveUpload: ((value: MockMediaUploadSuccess | PromiseLike<MockMediaUploadSuccess>) => void) | undefined;
    vi.mocked(uploadMediaApiMediaUploadsPost).mockReturnValue(
      new Promise<MockMediaUploadSuccess>((resolve) => {
        resolveUpload = resolve;
      }),
    );
    const { result } = renderHook(() => useImageAttachment({ client_image_resize_effective: false }));

    await act(async () => {
      await result.current.ingest(filesToAttachmentItems([new File(["img"], "late.jpg", { type: "image/jpeg" })]));
    });
    await waitFor(() => expect(result.current.attachedImages[0].state).toBe("uploading"));

    act(() => {
      result.current.removeImage(result.current.attachedImages[0].clientId);
    });
    expect(result.current.attachedImages).toEqual([]);

    await act(async () => {
      resolveUpload?.(createMockMediaUploadResult(PENDING_KEY));
    });

    await waitFor(() => expect(mockDeletePendingKeys).toHaveBeenCalledWith([PENDING_KEY]));
    expect(result.current.attachedImages).toEqual([]);
  });

  it("getPendingKeys returns only keys for images that completed upload", async () => {
    const { result } = renderHook(() => useImageAttachment({ client_image_resize_effective: false }));
    const file = new File(["img"], "photo.jpg", { type: "image/jpeg" });

    await act(async () => {
      await result.current.ingest(filesToAttachmentItems([file]));
    });

    await waitFor(() => expect(result.current.isUploading).toBe(false));

    expect(result.current.getPendingKeys()).toEqual([PENDING_KEY]);
  });
});
