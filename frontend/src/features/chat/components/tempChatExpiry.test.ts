import { describe, expect, it } from "vitest";
import type { ComposerAttachment } from "@/features/chat/hooks/useComposerAttachments.types";
import { trustedClientAttachmentId } from "@/types/local-ids";
import { parseMediaAssetId, trustedByteSize, trustedTextAttachmentFilename } from "@/types/semantic-types.gen";
import { hasTemporaryExpiringAttachments } from "./tempChatExpiry";

const temporaryImageAttachment = (): ComposerAttachment => {
  const clientId = trustedClientAttachmentId("temporary-image");
  return {
    kind: "image",
    clientId,
    item: {
      clientId,
      name: "upload.png",
      previewUrl: "blob:upload",
      blob: new Blob(),
      originalSizeBytes: trustedByteSize(1),
      mimeType: "image/png",
      contentType: "image/png",
      pendingKey: parseMediaAssetId("22222222-2222-4222-8222-222222222222"),
      uploadId: null,
      expiresAt: null,
      state: "uploaded",
      error: null,
      errorCode: null,
      failureKind: null,
      retryable: false,
    },
  };
};

const existingImageAttachment = (): ComposerAttachment => {
  const clientId = trustedClientAttachmentId("existing-image");
  return {
    kind: "existing",
    clientId,
    item: {
      kind: "image",
      clientId,
      assetId: parseMediaAssetId("11111111-1111-4111-8111-111111111111"),
      name: "library.png",
      filename: "library.png",
      contentType: "image/png",
      originalSizeBytes: trustedByteSize(1),
      previewUrl: null,
      downloadUrl: "https://example.com/library.png",
    },
  };
};

const textAttachment = (): ComposerAttachment => {
  const clientId = trustedClientAttachmentId("text-attachment");
  return {
    kind: "text",
    clientId,
    item: {
      clientId,
      name: trustedTextAttachmentFilename("note.txt"),
      sizeBytes: trustedByteSize(4),
      text: "note",
    },
  };
};

describe("hasTemporaryExpiringAttachments", () => {
  it("is false when there are no attachments", () => {
    expect(hasTemporaryExpiringAttachments([])).toBe(false);
  });

  it("is true for image attachments", () => {
    expect(hasTemporaryExpiringAttachments([temporaryImageAttachment()])).toBe(true);
  });

  it("is false for text attachments only", () => {
    expect(hasTemporaryExpiringAttachments([textAttachment()])).toBe(false);
  });

  it("is true when images and text attachments are both present", () => {
    expect(hasTemporaryExpiringAttachments([temporaryImageAttachment(), textAttachment()])).toBe(true);
  });

  it("is false for persistent media selected from the media library", () => {
    expect(hasTemporaryExpiringAttachments([existingImageAttachment()])).toBe(false);
  });
});
