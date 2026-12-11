import { act, render, renderHook, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { filesToAttachmentItems } from "@/features/chat/attachments/attachmentIngestion";
import { TestChatComposer as ChatComposer } from "@/features/chat/components/__tests__/fixtures/TestChatComposer";
import { useImageAttachment } from "@/features/chat/hooks/useImageAttachment";
import { createMockMediaUploadResult } from "@/features/chat/test-utils";
import { buildMediaAssetId } from "@/test/utils/semantic-type-builders";
import { uploadMediaApiMediaUploadsPost } from "@/types/api/sdk.gen";

const resizeSetting = vi.hoisted(() => ({ effective: false }));

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => {
      if (key === "chat.attachment.failedSendBlocked") return "Remove failed uploads or retry them before sending.";
      return key;
    },
  }),
}));

vi.mock("@/types/api/sdk.gen", () => ({
  uploadMediaApiMediaUploadsPost: vi.fn(),
  deletePendingMediaApiMediaPendingDeletionsPost: vi.fn(),
}));

vi.mock("@/hooks/useTempChatReset", () => ({
  useTempChatReset: () => ({
    registerResetHandler: vi.fn().mockReturnValue(vi.fn()),
    triggerReset: vi.fn(),
  }),
}));

vi.mock("@/hooks/useComposerDirty", () => ({
  useComposerDirty: () => ({
    dirty: { hasText: false, hasImages: false },
    setDirty: vi.fn(),
    discardDraft: vi.fn(),
    registerDraftDiscardHandler: vi.fn().mockReturnValue(vi.fn()),
  }),
}));

vi.mock("@/features/chat/hooks/usePendingMediaCleanup", () => ({
  usePendingMediaCleanup: () => ({
    deletePendingKeys: vi.fn(),
    flushPendingDeleteKeys: vi.fn(),
  }),
}));

vi.mock("@/hooks/useUserSetting", () => ({
  useUserSetting: () => ({
    setting: {
      client_image_resize_max_side_px: 600,
      temporary_attachment_retention_hours: 2,
      settings: {
        chat: { composer_text_draft_persistence_enabled: true },
        attachments: { long_text_paste_auto_attach_threshold_bytes: null, client_image_resize_enabled: true },
      },
      client_image_resize_effective: resizeSetting.effective,
    },
    isLoading: false,
  }),
}));

if (typeof window !== "undefined") {
  window.URL.createObjectURL = vi.fn().mockReturnValue("blob:mock-url");
  window.URL.revokeObjectURL = vi.fn();
}

describe("attachment upload failure UX", () => {
  const mediaAssetId = buildMediaAssetId("11111111-1111-4111-8111-111111111111");
  const defaultComposerProps = {
    onSendMessage: vi.fn(),
    onStopMessage: vi.fn(),
    onExport: vi.fn(),
    onFormatChange: vi.fn(),
    isLoading: false,
    messages: [],
    exportFormat: "json" as const,
    selectedRole: "user" as const,
    onRoleChange: vi.fn(),
  };

  beforeEach(() => {
    vi.clearAllMocks();
    resizeSetting.effective = false;
  });

  it("keeps a failed upload in the draft, blocks image parts, and retries successfully", async () => {
    vi.mocked(uploadMediaApiMediaUploadsPost)
      .mockRejectedValueOnce(new TypeError("Failed to fetch"))
      .mockResolvedValueOnce(createMockMediaUploadResult(mediaAssetId));
    const { result } = renderHook(() => useImageAttachment({ client_image_resize_effective: false }));
    const file = new File(["dummy-image"], "retry.png", { type: "image/png" });

    await act(async () => {
      await result.current.ingest(filesToAttachmentItems([file]));
    });

    await waitFor(() => {
      expect(result.current.attachedImages[0].state).toBe("failed");
    });
    expect(result.current.attachedImages[0]).toMatchObject({
      errorCode: null,
      failureKind: "network",
      retryable: true,
    });
    expect(result.current.hasFailedImages).toBe(true);
    expect(result.current.buildImageParts()).toEqual([]);

    await act(async () => {
      await result.current.retryUpload(result.current.attachedImages[0].clientId);
    });

    expect(uploadMediaApiMediaUploadsPost).toHaveBeenCalledTimes(2);
    expect(result.current.attachedImages[0]).toMatchObject({
      state: "uploaded",
      pendingKey: mediaAssetId,
      error: null,
    });
    expect(result.current.buildImageParts()).toHaveLength(1);
  });

  it("aborts an in-flight upload when the composer image is removed", async () => {
    vi.mocked(uploadMediaApiMediaUploadsPost).mockImplementation(
      () =>
        new Promise<never>(() => {
          // Keep the upload pending so removeImage owns cancellation.
        }),
    );
    const { result } = renderHook(() => useImageAttachment({ client_image_resize_effective: false }));

    await act(async () => {
      await result.current.ingest(
        filesToAttachmentItems([new File(["dummy-image"], "abort.png", { type: "image/png" })]),
      );
    });
    await waitFor(() => expect(uploadMediaApiMediaUploadsPost).toHaveBeenCalledOnce());
    const uploadOptions = vi.mocked(uploadMediaApiMediaUploadsPost).mock.calls[0]?.[0];
    expect(uploadOptions.signal?.aborted).toBe(false);

    act(() => {
      result.current.removeImage(result.current.attachedImages[0].clientId);
    });

    expect(uploadOptions.signal?.aborted).toBe(true);
    expect(result.current.attachedImages).toEqual([]);
  });

  it("cancels removed image preparation and continues preparing the remaining image", async () => {
    resizeSetting.effective = true;
    const callbacks: BlobCallback[] = [];
    class DeferredImage {
      onload: (() => void) | null = null;
      onerror: (() => void) | null = null;
      naturalWidth = 1200;
      naturalHeight = 800;
      set src(_value: string) {
        queueMicrotask(() => this.onload?.());
      }
    }
    const originalImage = globalThis.Image;
    const originalToBlob = HTMLCanvasElement.prototype.toBlob;
    const originalGetContext = HTMLCanvasElement.prototype.getContext;
    vi.stubGlobal("Image", DeferredImage);
    HTMLCanvasElement.prototype.getContext = vi.fn().mockReturnValue({ drawImage: vi.fn() });
    HTMLCanvasElement.prototype.toBlob = vi.fn((callback) => {
      callbacks.push(callback);
    });
    vi.mocked(uploadMediaApiMediaUploadsPost).mockResolvedValue(createMockMediaUploadResult(mediaAssetId));

    try {
      render(<ChatComposer {...defaultComposerProps} />);
      const fileInput = document.querySelector<HTMLInputElement>("#file-attachment-input");
      if (!fileInput) throw new Error("file attachment input is missing");
      await act(async () => {
        await userEvent.upload(fileInput, [
          new File(["first-image"], "first.png", { type: "image/png" }),
          new File(["second-image"], "second.png", { type: "image/png" }),
        ]);
      });

      await waitFor(() => expect(callbacks).toHaveLength(2));
      await waitFor(() => expect(screen.getByAltText("first.png")).toBeInTheDocument());
      const removeButtons = screen.getAllByLabelText("chat.attachment.removeImage");
      await userEvent.click(removeButtons[0]!);
      callbacks.forEach((callback) => {
        callback(new Blob(["prepared"], { type: "image/avif" }));
      });

      await waitFor(() => expect(uploadMediaApiMediaUploadsPost).toHaveBeenCalledOnce());
      expect(screen.getByAltText("second.png")).toBeInTheDocument();
      expect(screen.queryByAltText("first.png")).not.toBeInTheDocument();
      expect(URL.revokeObjectURL).toHaveBeenCalled();
    } finally {
      vi.stubGlobal("Image", originalImage);
      HTMLCanvasElement.prototype.toBlob = originalToBlob;
      HTMLCanvasElement.prototype.getContext = originalGetContext;
    }
  });

  it("keeps the preview through upload retry and sends the retried image part", async () => {
    vi.mocked(uploadMediaApiMediaUploadsPost)
      .mockRejectedValueOnce(new TypeError("Failed to fetch"))
      .mockResolvedValueOnce(createMockMediaUploadResult(mediaAssetId));
    const onSendMessage = vi.fn();
    render(<ChatComposer {...defaultComposerProps} onSendMessage={onSendMessage} />);

    const fileInput = document.querySelector<HTMLInputElement>("#file-attachment-input");
    if (!fileInput) throw new Error("file attachment input is missing");
    await act(async () => {
      await userEvent.upload(fileInput, new File(["dummy-image"], "retry-send.png", { type: "image/png" }));
    });

    await waitFor(() => {
      expect(screen.getByAltText("retry-send.png")).toBeInTheDocument();
      expect(screen.getByTitle("Remove failed uploads or retry them before sending.")).toBeDisabled();
    });

    await userEvent.click(screen.getByLabelText("chat.attachment.retryUpload"));
    await waitFor(() => {
      expect(screen.getByTitle("chat.actions.send")).not.toBeDisabled();
    });

    await userEvent.type(screen.getByRole("textbox"), "with image");
    await userEvent.click(screen.getByTitle("chat.actions.send"));
    expect(onSendMessage).toHaveBeenCalledWith(
      "with image",
      [
        expect.objectContaining({
          type: "image",
          media_asset_id: mediaAssetId,
        }),
      ],
      expect.any(Function),
    );
  });

  it("blocks sending while an attached image has a failed upload until the image is removed", async () => {
    vi.mocked(uploadMediaApiMediaUploadsPost).mockRejectedValueOnce(new TypeError("Failed to fetch"));
    const onSendMessage = vi.fn();
    render(<ChatComposer {...defaultComposerProps} onSendMessage={onSendMessage} />);

    const fileInput = document.querySelector<HTMLInputElement>("#file-attachment-input");
    if (!fileInput) throw new Error("file attachment input is missing");
    await act(async () => {
      await userEvent.upload(fileInput, new File(["dummy-image"], "failed.png", { type: "image/png" }));
    });

    await waitFor(() => {
      expect(screen.getByTitle("Remove failed uploads or retry them before sending.")).toBeDisabled();
    });

    await userEvent.click(screen.getByLabelText("chat.attachment.removeImage"));
    await waitFor(() => {
      expect(screen.queryByAltText("failed.png")).not.toBeInTheDocument();
    });

    await userEvent.type(screen.getByRole("textbox"), "text only");
    await waitFor(() => {
      expect(screen.getByTitle("chat.actions.send")).not.toBeDisabled();
    });
    await userEvent.click(screen.getByTitle("chat.actions.send"));
    expect(onSendMessage).toHaveBeenCalledWith("text only", undefined, expect.any(Function));
  });
});
