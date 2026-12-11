import { describe, expect, it } from "vitest";
import type { UploadedVisionImage } from "@/features/chat/services/imageAttachmentService";
import { buildByteSize, buildMediaAssetId, buildPartId } from "@/test/utils/semantic-type-builders";
import type { RenderableImagePart } from "@/types/chat";
import {
  createPendingEditImage,
  getKnownOriginalBytes,
  markEditImageUploaded,
  pendingEditImageToPart,
} from "./messageEditAttachmentUtils";

describe("pendingEditImageToPart", () => {
  it("uses the upload response's canonical content_type for media_type, not the preview blob MIME", () => {
    const file = new File(["source"], "photo.jpg", { type: "image/jpeg" });
    const pending = createPendingEditImage(file);

    const uploaded: UploadedVisionImage = {
      uploadId: buildMediaAssetId("upload-id"),
      pendingKey: buildMediaAssetId("pending-key"),
      expiresAt: null,
      blob: file,
      mimeType: "image/jpeg",
      contentType: "image/avif",
    };

    const uploadedImage = markEditImageUploaded(pending, uploaded);
    expect(uploadedImage.mimeType).toBe("image/jpeg");
    expect(uploadedImage.contentType).toBe("image/avif");

    const part = pendingEditImageToPart(uploadedImage);
    expect(part.media_type).toBe("image/avif");
    expect(part.media_asset_id).toBe(uploaded.pendingKey);
    expect(part.filename).toBe("photo.jpg");
  });
});

describe("getKnownOriginalBytes", () => {
  const retainedImage = (originalSizeBytes: RenderableImagePart["original_size_bytes"]): RenderableImagePart => ({
    id: buildPartId(`part-${String(originalSizeBytes)}`),
    type: "image",
    media_type: "image/png",
    media_asset_id: buildMediaAssetId(`asset-${String(originalSizeBytes)}`),
    filename: null,
    original_size_bytes: originalSizeBytes,
  });

  it("sums known retained sizes and excludes unknown ones instead of counting them as zero", () => {
    const pending = createPendingEditImage(new File(["abcd"], "new.png", { type: "image/png" }));

    expect(
      getKnownOriginalBytes(
        [retainedImage(buildByteSize(100)), retainedImage(null), retainedImage(undefined)],
        [pending],
      ),
    ).toBe(104);
    expect(getKnownOriginalBytes([retainedImage(null)], [])).toBe(0);
  });
});
