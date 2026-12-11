import { describe, expect, it } from "vitest";
import { createMockMediaItem } from "@/test/mocks/media";
import { IMAGE_MAX_PER_MESSAGE } from "@/types/api/contracts.gen";
import { trustedClientAttachmentId } from "@/types/local-ids";
import { parseMediaAssetId, trustedByteSize, trustedTextAttachmentFilename } from "@/types/semantic-types.gen";
import { mediaItemToAttachment } from "../attachments/mediaSelection";
import {
  canAddExistingMedia,
  getComposerAttachmentAdmissionState,
  getComposerAttachmentLimitState,
  reorderComposerAttachments,
} from "./useComposerAttachments";
import { buildOrderedComposerPart, type ComposerAttachment } from "./useComposerAttachments.types";

const attachment = (kind: "text" | "image" | "existing", clientId: string): ComposerAttachment => {
  const id = trustedClientAttachmentId(clientId);
  if (kind === "text") {
    return {
      kind,
      clientId: id,
      item: {
        clientId: id,
        name: trustedTextAttachmentFilename("note.txt"),
        sizeBytes: trustedByteSize(4),
        text: "note",
      },
    };
  }
  if (kind === "image") {
    return {
      kind,
      clientId: id,
      item: {
        clientId: id,
        name: "image.png",
        previewUrl: "blob:image",
        blob: new Blob(),
        originalSizeBytes: trustedByteSize(1),
        mimeType: "image/png",
        contentType: "image/png",
        pendingKey: null,
        uploadId: null,
        expiresAt: null,
        state: "uploading",
        error: null,
        errorCode: null,
        failureKind: null,
        retryable: false,
      },
    };
  }
  const assetId = parseMediaAssetId("11111111-1111-4111-8111-111111111111");
  return {
    kind,
    clientId: id,
    item: {
      kind: "image",
      clientId: id,
      assetId,
      name: "media.png",
      filename: "media.png",
      contentType: "image/png",
      originalSizeBytes: trustedByteSize(1),
      previewUrl: null,
      downloadUrl: "https://example.com/media.png",
    },
  };
};

describe("getComposerAttachmentLimitState", () => {
  it("keeps drop and attach controls available when another modality can still accept items", () => {
    expect(
      getComposerAttachmentLimitState({
        imageCount: IMAGE_MAX_PER_MESSAGE,
      }),
    ).toEqual({ isAtImageLimit: true });
  });

  it("keeps other attachment controls available after the audio limit", () => {
    expect(
      getComposerAttachmentLimitState({
        imageCount: 0,
      }),
    ).toEqual({ isAtImageLimit: false });
  });
});

describe("composer attachment admission", () => {
  it("counts existing media together with new uploads and tracks their asset ids", () => {
    const existing = attachment("existing", "media-1");
    const uploaded = attachment("image", "image-1");
    const uploadedAssetId = parseMediaAssetId("22222222-2222-4222-8222-222222222222");
    if (uploaded.kind !== "image") throw new Error("fixture must be an image");
    uploaded.item.pendingKey = uploadedAssetId;

    const state = getComposerAttachmentAdmissionState([existing, uploaded]);

    expect(state.imageCount).toBe(2);
    if (existing.kind !== "existing") throw new Error("fixture must be existing media");
    expect(state.assetIds).toEqual(new Set([existing.item.assetId, uploadedAssetId]));
  });

  it("rejects selecting an asset already represented by a new upload", () => {
    const uploaded = attachment("image", "image-1");
    const assetId = parseMediaAssetId("33333333-3333-4333-8333-333333333333");
    if (uploaded.kind !== "image") throw new Error("fixture must be an image");
    uploaded.item.pendingKey = assetId;
    const existingCandidate = {
      kind: "image" as const,
      clientId: trustedClientAttachmentId("existing-candidate"),
      assetId,
      name: "same.png",
      filename: "same.png",
      contentType: "image/png",
      originalSizeBytes: trustedByteSize(1),
      previewUrl: null,
      downloadUrl: "https://example.com/same.png",
    };

    expect(
      canAddExistingMedia({
        attachment: existingCandidate,
        attachments: [uploaded],
        imageAttachDisabled: false,
        audioAttachDisabled: false,
      }),
    ).toBe(false);
  });

  it("does not pass an inventory display-name fallback into the optimistic composer part", () => {
    const item = mediaItemToAttachment(
      createMockMediaItem({
        media_asset_id: parseMediaAssetId("44444444-4444-4444-8444-444444444444"),
        display_name: "44444444-4444-4444-8444-444444444444",
        original_filename: null,
      }),
    );
    expect(item).not.toBeNull();
    if (!item) return;

    const parts = buildOrderedComposerPart(
      { kind: "existing", clientId: item.clientId, item },
      new Map(),
      new Map(),
      [],
      [],
    );

    expect(parts[0]).toMatchObject({ media_asset_id: item.assetId, filename: null });
  });
});

describe("reorderComposerAttachments", () => {
  it("reorders the single composer union without losing interleaved entries", () => {
    const attachments = [
      attachment("text", "text-1"),
      attachment("image", "image-1"),
      attachment("existing", "media-1"),
    ];

    const reordered = reorderComposerAttachments(attachments, 2, 0);

    expect(reordered.map(({ kind, clientId }) => `${kind}:${clientId}`)).toEqual([
      "existing:media-1",
      "text:text-1",
      "image:image-1",
    ]);
    expect(attachments.map(({ kind, clientId }) => `${kind}:${clientId}`)).toEqual([
      "text:text-1",
      "image:image-1",
      "existing:media-1",
    ]);
  });
});
