import { beforeEach, describe, expect, it, vi } from "vitest";
import { createMockMediaUploadResult } from "@/features/chat/test-utils";
import { buildMediaAssetId } from "@/test/utils/semantic-type-builders";
import { uploadMediaApiMediaUploadsPost } from "@/types/api/sdk.gen";
import { parseByteSize } from "@/types/semantic-types.gen";
import { resizeImageIfNeeded } from "../hooks/internal/imageResize";
import { RequiredClientImageResizeError, uploadVisionImage } from "./imageAttachmentService";

vi.mock("@/types/api/sdk.gen", () => ({
  deletePendingMediaApiMediaPendingDeletionsPost: vi.fn(),
  uploadMediaApiMediaUploadsPost: vi.fn(),
}));

vi.mock("../hooks/internal/imageResize", () => ({
  resizeImageIfNeeded: vi.fn(),
}));

describe("uploadVisionImage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("does not fall back to raw upload when required client resize fails", async () => {
    const source = new File(["source"], "large.png", { type: "image/png" });
    vi.mocked(resizeImageIfNeeded).mockRejectedValueOnce(new Error("Canvas toBlob failed"));

    await expect(
      uploadVisionImage(source, "image/png", {
        client_image_resize_effective: true,
        client_image_resize_policy: "required",
        client_image_resize_strategy: {
          maxSidePx: 1024,
          maxBytes: parseByteSize(1_000_000),
          avifQualityRatio: 0.8,
        },
      }),
    ).rejects.toBeInstanceOf(RequiredClientImageResizeError);

    expect(uploadMediaApiMediaUploadsPost).not.toHaveBeenCalled();
  });

  it("keeps raw upload fallback for user-configurable resize failures", async () => {
    const source = new File(["source"], "large.png", { type: "image/png" });
    vi.mocked(resizeImageIfNeeded).mockRejectedValueOnce(new Error("Canvas toBlob failed"));
    vi.mocked(uploadMediaApiMediaUploadsPost).mockResolvedValueOnce(
      createMockMediaUploadResult(buildMediaAssetId("11111111-1111-4111-8111-111111111111"), {
        expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
      }),
    );

    await uploadVisionImage(source, "image/png", {
      client_image_resize_effective: true,
      client_image_resize_policy: "user_configurable",
      client_image_resize_strategy: {
        maxSidePx: 1024,
        maxBytes: parseByteSize(1_000_000),
        avifQualityRatio: 0.8,
      },
    });

    expect(uploadMediaApiMediaUploadsPost).toHaveBeenCalledWith(
      expect.objectContaining({
        body: expect.objectContaining({
          file: expect.any(File),
          processing_source: "raw",
        }),
      }),
    );
  });
});
