import { act, render, renderHook, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { filesToAttachmentItems } from "@/features/chat/attachments/attachmentIngestion";
import { TestChatComposer as ChatComposer } from "@/features/chat/components/__tests__/fixtures/TestChatComposer";
import { MAX_IMAGE_ATTACHMENTS, useImageAttachment } from "@/features/chat/hooks/useImageAttachment";
import { createMockMediaUploadResult } from "@/features/chat/test-utils";
import { buildMediaAssetId } from "@/test/utils/semantic-type-builders";
import { uploadMediaApiMediaUploadsPost } from "@/types/api/sdk.gen";

const mockUserSetting = vi.hoisted(() => ({
  setting: {
    client_image_resize_effective: true,
    temporary_attachment_retention_hours: 2,
    settings: {
      chat: { composer_text_draft_persistence_enabled: true },
      attachments: { long_text_paste_auto_attach_threshold_bytes: null, client_image_resize_enabled: true },
    },
  },
}));

// Translation mock
vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string, options?: Record<string, unknown>) => {
      if (key === "chat.attachment.maxReached") return `maxReached:${options?.max}`;
      if (key === "chat.attachment.tempChatExpiredWarningOne") return `tempChatExpiredWarningOne:${options?.count}`;
      if (key === "chat.attachment.tempChatExpiredWarningOther") {
        return `tempChatExpiredWarningOther:${options?.count}`;
      }
      if (key === "chat.attachment.failedSendBlocked") return "Remove failed uploads or retry them before sending.";
      return key;
    },
  }),
}));

// API mock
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
    setting: mockUserSetting.setting,
    isLoading: false,
  }),
}));

// Browser API mocks
if (typeof window !== "undefined") {
  window.URL.createObjectURL = vi.fn().mockReturnValue("blob:mock-url");
  window.URL.revokeObjectURL = vi.fn();
}

let mockImageNaturalWidth = 3000;
let mockImageNaturalHeight = 2000;
let mockImageShouldError = false;

// Image and Canvas mocks for resize testing
class MockImage {
  onload: (() => void) | null = null;
  onerror: (() => void) | null = null;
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
    setTimeout(() => {
      if (mockImageShouldError) {
        this.onerror?.();
        return;
      }
      this.onload?.();
    }, 0);
  }
}

describe("Image Attachment Pipeline", () => {
  const mediaAssetId = buildMediaAssetId("11111111-1111-4111-8111-111111111111");
  beforeEach(() => {
    vi.clearAllMocks();
    vi.stubGlobal("Image", MockImage);
    mockImageNaturalWidth = 3000;
    mockImageNaturalHeight = 2000;
    mockImageShouldError = false;
    mockUserSetting.setting.temporary_attachment_retention_hours = 2;

    // Canvas getContext mock
    HTMLCanvasElement.prototype.getContext = vi.fn().mockReturnValue({
      drawImage: vi.fn(),
    });

    // Canvas.toBlob mock
    HTMLCanvasElement.prototype.toBlob = vi.fn().mockImplementation((callback) => {
      callback(new Blob(["mock-resized-blob"], { type: "image/jpeg" }));
    });

    vi.mocked(uploadMediaApiMediaUploadsPost).mockResolvedValue(createMockMediaUploadResult(mediaAssetId));
  });

  describe("useImageAttachment Hook", () => {
    it("should upload and build image parts with 'resized' variant when autoResize is true", async () => {
      const { result } = renderHook(() => useImageAttachment({ client_image_resize_effective: true }));
      const file = new File(["dummy-image-content-large"], "test.png", { type: "image/png" });

      await act(async () => {
        await result.current.ingest(filesToAttachmentItems([file]));
      });

      await waitFor(() => {
        expect(result.current.isUploading).toBe(false);
      });

      expect(result.current.attachedImages.length).toBe(1);
      expect(result.current.attachedImages[0].pendingKey).toBe(mediaAssetId);

      const parts = result.current.buildImageParts();
      expect(parts.length).toBe(1);
      expect(parts[0].media_asset_id).toBe(mediaAssetId);
      expect(parts[0].media_type).toBe("image/avif");
      expect(parts[0].original_size_bytes).toBe(file.size);
      expect(parts[0]).toMatchObject({
        display_url: `/api/media/assets/${mediaAssetId}/content?representation=display`,
        full_url: `/api/media/assets/${mediaAssetId}/content?representation=full`,
        download_url: `/api/media/assets/${mediaAssetId}/content?representation=download`,
      });
    });

    it("should upload and build image parts with 'original' variant when autoResize is false", async () => {
      const { result } = renderHook(() => useImageAttachment({ client_image_resize_effective: false }));
      const file = new File(["dummy-image-content"], "test.png", { type: "image/png" });

      await act(async () => {
        await result.current.ingest(filesToAttachmentItems([file]));
      });

      await waitFor(() => {
        expect(result.current.isUploading).toBe(false);
      });

      expect(result.current.attachedImages.length).toBe(1);
      // The server transforms every vision upload to canonical AVIF regardless of client resize,
      // and the preview blob keeps the real request MIME type separately.
      expect(result.current.attachedImages[0].mimeType).toBe("image/png");
      const parts = result.current.buildImageParts();
      expect(parts.length).toBe(1);
      expect(parts[0].media_asset_id).toBe(mediaAssetId);
      // media_type must come from the upload response's canonical content_type, not the raw request MIME.
      expect(parts[0].media_type).toBe("image/avif");
      expect(parts[0]).toMatchObject({
        display_url: `/api/media/assets/${mediaAssetId}/content?representation=display`,
        full_url: `/api/media/assets/${mediaAssetId}/content?representation=full`,
        download_url: `/api/media/assets/${mediaAssetId}/content?representation=download`,
      });
    });

    it("should respect MAX_IMAGE_ATTACHMENTS", async () => {
      const { result } = renderHook(() => useImageAttachment({ client_image_resize_effective: true }));
      const files = Array.from({ length: MAX_IMAGE_ATTACHMENTS + 2 }).map(
        (_, i) => new File(["dummy"], `test-${i}.png`, { type: "image/png" }),
      );

      await act(async () => {
        await result.current.ingest(filesToAttachmentItems(files));
      });

      expect(result.current.attachedImages.length).toBe(MAX_IMAGE_ATTACHMENTS);
    });

    it("should reject a file that exceeds the bytes limit", async () => {
      const { result } = renderHook(() => useImageAttachment({ client_image_resize_effective: false }));
      // 16 MB File (Limit is 15 MB)
      const hugeFile = new File([new ArrayBuffer(16 * 1024 * 1024)], "huge.png", { type: "image/png" });

      let ingestionResult: Awaited<ReturnType<typeof result.current.ingest>> | undefined;
      await act(async () => {
        ingestionResult = await result.current.ingest(filesToAttachmentItems([hugeFile]));
      });

      expect(ingestionResult?.rejected[0]?.reason).toBe("total_size_limit");
      expect(result.current.attachedImages).toEqual([]);
      expect(result.current.exceedsLimit).toBe(false);
    });

    it("should upload the original file without canvas resize when the image is already small", async () => {
      mockImageNaturalWidth = 640;
      mockImageNaturalHeight = 480;
      const { result } = renderHook(() => useImageAttachment({ client_image_resize_effective: true }));
      const file = new File(["small-image"], "small.png", { type: "image/png" });

      await act(async () => {
        await result.current.ingest(filesToAttachmentItems([file]));
      });

      await waitFor(() => {
        expect(result.current.isUploading).toBe(false);
      });

      expect(HTMLCanvasElement.prototype.getContext).not.toHaveBeenCalled();
      expect(HTMLCanvasElement.prototype.toBlob).not.toHaveBeenCalled();
      expect(result.current.attachedImages[0].blob).toBe(file);
      expect(result.current.attachedImages[0].mimeType).toBe("image/png");
      expect(uploadMediaApiMediaUploadsPost).toHaveBeenCalledWith(
        expect.objectContaining({
          body: {
            file: expect.objectContaining({
              name: "small.png",
              type: "image/png",
            }),
            purpose: "vision",
            processing_source: "raw",
          },
        }),
      );
    });

    it("should fall back when canvas context is unavailable", async () => {
      HTMLCanvasElement.prototype.getContext = vi.fn().mockReturnValue(null);
      const { result } = renderHook(() => useImageAttachment({ client_image_resize_effective: true }));
      const file = new File(["large-image"], "large.png", { type: "image/png" });

      await act(async () => {
        await result.current.ingest(filesToAttachmentItems([file]));
      });

      await waitFor(() => {
        expect(result.current.attachedImages[0].state).toBe("uploaded");
      });
      expect(result.current.attachedImages[0].error).toBeNull();
      expect(uploadMediaApiMediaUploadsPost).toHaveBeenCalledOnce();
    });

    it("should fall back when canvas toBlob returns null", async () => {
      HTMLCanvasElement.prototype.toBlob = vi.fn().mockImplementation((callback) => {
        callback(null);
      });
      const { result } = renderHook(() => useImageAttachment({ client_image_resize_effective: true }));
      const file = new File(["large-image"], "large.png", { type: "image/png" });

      await act(async () => {
        await result.current.ingest(filesToAttachmentItems([file]));
      });

      await waitFor(() => {
        expect(result.current.attachedImages[0].state).toBe("uploaded");
      });
      expect(result.current.attachedImages[0].error).toBeNull();
      expect(uploadMediaApiMediaUploadsPost).toHaveBeenCalledOnce();
    });

    it("should fall back when image loading fails", async () => {
      mockImageShouldError = true;
      const { result } = renderHook(() => useImageAttachment({ client_image_resize_effective: true }));
      const file = new File(["broken-image"], "broken.png", { type: "image/png" });

      await act(async () => {
        await result.current.ingest(filesToAttachmentItems([file]));
      });

      await waitFor(() => {
        expect(result.current.attachedImages[0].state).toBe("uploaded");
      });
      expect(result.current.attachedImages[0].error).toBeNull();
      expect(uploadMediaApiMediaUploadsPost).toHaveBeenCalledOnce();
    });

    it("should revoke the preview URL when an image is removed", async () => {
      vi.mocked(window.URL.createObjectURL).mockReturnValue("blob:preview-remove");
      const { result } = renderHook(() => useImageAttachment({ client_image_resize_effective: false }));
      const file = new File(["dummy-image"], "test.png", { type: "image/png" });

      await act(async () => {
        await result.current.ingest(filesToAttachmentItems([file]));
      });

      await waitFor(() => {
        expect(result.current.isUploading).toBe(false);
      });

      const clientId = result.current.attachedImages[0].clientId;
      act(() => {
        result.current.removeImage(clientId);
      });

      expect(window.URL.revokeObjectURL).toHaveBeenCalledWith("blob:preview-remove");
      expect(result.current.attachedImages).toHaveLength(0);
    });

    it("should revoke all preview URLs when images are cleared", async () => {
      vi.mocked(window.URL.createObjectURL)
        .mockReturnValueOnce("blob:preview-one")
        .mockReturnValueOnce("blob:preview-two");
      const { result } = renderHook(() => useImageAttachment({ client_image_resize_effective: false }));
      const files = [
        new File(["dummy-image-one"], "one.png", { type: "image/png" }),
        new File(["dummy-image-two"], "two.png", { type: "image/png" }),
      ];

      await act(async () => {
        await result.current.ingest(filesToAttachmentItems(files));
      });

      await waitFor(() => {
        expect(result.current.isUploading).toBe(false);
      });

      act(() => {
        result.current.clearImages();
      });

      expect(window.URL.revokeObjectURL).toHaveBeenCalledWith("blob:preview-one");
      expect(window.URL.revokeObjectURL).toHaveBeenCalledWith("blob:preview-two");
      expect(result.current.attachedImages).toHaveLength(0);
    });
  });

  describe("ChatComposer UI Integration", () => {
    const defaultProps = {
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

    it("should disable attachment button when maximum attachments is reached", async () => {
      const user = userEvent.setup();
      render(<ChatComposer {...defaultProps} />);

      const fileInput = document.querySelector<HTMLInputElement>("#file-attachment-input");
      if (!fileInput) throw new Error("file attachment input is missing");
      expect(fileInput).toBeInTheDocument();

      await user.click(screen.getByTitle("chat.attachment.addMenu"));
      expect(document.querySelector<HTMLElement>("#attach-file-button")).not.toHaveAttribute("aria-disabled", "true");
      await user.keyboard("{Escape}");

      // Create 5 dummy files
      const files = Array.from({ length: 5 }).map(
        (_, i) => new File(["dummy"], `test-${i}.png`, { type: "image/png" }),
      );

      await act(async () => {
        await userEvent.upload(fileInput, files);
      });

      await user.click(screen.getByTitle("chat.attachment.addMenu"));
      await waitFor(() => {
        const attachButton = document.querySelector<HTMLElement>("#attach-file-button");
        expect(attachButton).toHaveAttribute("aria-disabled", "true");
        expect(attachButton).toHaveAttribute("title", `maxReached:${MAX_IMAGE_ATTACHMENTS}`);
      });
    });

    it("should show tempchat warning only when isTempMode is true and images are attached", async () => {
      const { rerender } = render(<ChatComposer {...defaultProps} isTempMode={false} />);

      // Warning should not be present initially
      expect(screen.queryByRole("alert")).not.toBeInTheDocument();

      const fileInput = document.querySelector<HTMLInputElement>("#file-attachment-input");
      if (!fileInput) throw new Error("file attachment input is missing");
      const file = new File(["dummy"], "test.png", { type: "image/png" });

      // Attach file in non-temp mode
      await act(async () => {
        await userEvent.upload(fileInput, file);
      });

      await waitFor(() => {
        expect(screen.getByAltText("test.png")).toBeInTheDocument();
      });
      expect(screen.queryByRole("alert")).not.toBeInTheDocument();

      // Rerender with isTempMode = true
      rerender(<ChatComposer {...defaultProps} isTempMode={true} />);

      await waitFor(() => {
        const warning = screen.getByRole("alert");
        expect(warning).toBeInTheDocument();
        expect(warning).toHaveTextContent("tempChatExpiredWarningOther:2");
      });
    });

    it("keeps the attachment menu available when only image input is unsupported", async () => {
      const user = userEvent.setup();
      render(<ChatComposer {...defaultProps} imageAttachDisabled={true} />);

      await user.click(screen.getByTitle("chat.attachment.addMenu"));
      const attachButton = document.querySelector<HTMLElement>("#attach-file-button");
      expect(attachButton).not.toHaveAttribute("aria-disabled", "true");
    });

    it("should send uploaded image parts from the composer", async () => {
      vi.mocked(window.URL.createObjectURL).mockReturnValue("blob:composer-preview");
      const onSendMessage = vi.fn();
      render(<ChatComposer {...defaultProps} onSendMessage={onSendMessage} />);

      const fileInput = document.querySelector<HTMLInputElement>("#file-attachment-input");
      if (!fileInput) throw new Error("file attachment input is missing");
      const file = new File(["dummy-image"], "test.png", { type: "image/png" });

      await act(async () => {
        await userEvent.upload(fileInput, file);
      });

      await waitFor(() => {
        expect(uploadMediaApiMediaUploadsPost).toHaveBeenCalledOnce();
      });
      await waitFor(() => {
        expect(screen.getByTitle("chat.actions.send")).not.toBeDisabled();
      });

      await userEvent.click(screen.getByTitle("chat.actions.send"));

      expect(onSendMessage).toHaveBeenCalledWith(
        "",
        [
          expect.objectContaining({
            type: "image",
            media_type: "image/avif",
            media_asset_id: mediaAssetId,
          }),
        ],
        expect.any(Function),
      );
    });
  });
});
