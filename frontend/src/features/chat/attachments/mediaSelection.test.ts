import { describe, expect, it } from "vitest";
import { createMockMediaItem } from "@/test/mocks/media";
import { buildByteSize, buildMediaAssetId } from "@/test/utils/semantic-type-builders";
import {
  classifyMediaItem,
  getExistingMediaAdmissionReason,
  isSelectableMediaItem,
  MEDIA_SELECTION_REASON,
  mediaItemToAttachment,
  mediaItemToPart,
} from "./mediaSelection";

describe("media selection contract", () => {
  it("accepts only persistent vision and provider-compatible audio assets", () => {
    expect(isSelectableMediaItem(createMockMediaItem({ state: "persistent", purpose: "vision" }))).toBe(true);
    expect(
      isSelectableMediaItem(createMockMediaItem({ state: "persistent", purpose: "audio", content_type: "audio/mpeg" })),
    ).toBe(true);
    expect(isSelectableMediaItem(createMockMediaItem({ state: "temporary" }))).toBe(false);
    expect(isSelectableMediaItem(createMockMediaItem({ purpose: "document" }))).toBe(false);
    expect(
      isSelectableMediaItem(
        createMockMediaItem({ purpose: "audio", content_type: "audio/ogg", audio_properties: { duration_seconds: 1 } }),
      ),
    ).toBe(false);
    expect(isSelectableMediaItem(createMockMediaItem({ content_type: null }))).toBe(false);
  });

  it.each([
    ["temporary", createMockMediaItem({ state: "temporary" }), MEDIA_SELECTION_REASON.NOT_PERSISTENT],
    ["deleting", createMockMediaItem({ state: "deleting" }), MEDIA_SELECTION_REASON.NOT_PERSISTENT],
    ["missing type", createMockMediaItem({ content_type: null }), MEDIA_SELECTION_REASON.MISSING_CONTENT_TYPE],
    ["document", createMockMediaItem({ purpose: "document" }), MEDIA_SELECTION_REASON.UNSUPPORTED_PURPOSE],
    [
      "unsupported image MIME",
      createMockMediaItem({ content_type: "image/gif" }),
      MEDIA_SELECTION_REASON.UNSUPPORTED_MIME,
    ],
    [
      "unsupported audio MIME",
      createMockMediaItem({ purpose: "audio", content_type: "audio/ogg" }),
      MEDIA_SELECTION_REASON.UNSUPPORTED_MIME,
    ],
  ])("classifies %s with a stable static reason", (_label, item, reason) => {
    expect(classifyMediaItem(item)).toBe(reason);
    expect(isSelectableMediaItem(item)).toBe(false);
  });

  it("keeps previewless images selectable when their admission rules allow them", () => {
    const item = createMockMediaItem({ preview_url: null });

    expect(classifyMediaItem(item)).toBeNull();
    expect(isSelectableMediaItem(item)).toBe(true);
  });

  it("classifies context admission with duplicate, model, count, and size precedence", () => {
    const image = mediaItemToAttachment(createMockMediaItem({ media_asset_id: buildMediaAssetId("duplicate") }));
    expect(image).not.toBeNull();
    if (!image) return;

    const baseContext = {
      imageCount: 0,
      audioCount: 0,
      imageBytes: buildByteSize(0),
      assetIds: new Set<ReturnType<typeof buildMediaAssetId>>(),
      imageAttachDisabled: false,
      audioAttachDisabled: false,
    };
    expect(
      getExistingMediaAdmissionReason({
        attachment: image,
        ...baseContext,
        assetIds: new Set([image.assetId]),
        imageAttachDisabled: true,
      }),
    ).toBe(MEDIA_SELECTION_REASON.ALREADY_ATTACHED);
    expect(getExistingMediaAdmissionReason({ attachment: image, ...baseContext, imageAttachDisabled: true })).toBe(
      MEDIA_SELECTION_REASON.MODEL_UNSUPPORTED,
    );
    expect(
      getExistingMediaAdmissionReason({
        attachment: image,
        ...baseContext,
        imageCount: 5,
      }),
    ).toBe(MEDIA_SELECTION_REASON.MAX_COUNT);
    expect(
      getExistingMediaAdmissionReason({
        attachment: image,
        ...baseContext,
        imageBytes: buildByteSize(15_728_000),
      }),
    ).toBe(MEDIA_SELECTION_REASON.SIZE_LIMIT);
    expect(getExistingMediaAdmissionReason({ attachment: image, ...baseContext })).toBeNull();
  });

  it("uses inventory canonical metadata and source-size fallback when building parts", () => {
    const item = createMockMediaItem({
      media_asset_id: buildMediaAssetId("existing-image"),
      state: "persistent",
      content_type: "image/avif",
      source_size_bytes: null,
      original_variant_size_bytes: buildByteSize(321),
    });
    const attachment = mediaItemToAttachment(item);
    expect(attachment).toMatchObject({
      assetId: item.media_asset_id,
      contentType: "image/avif",
      originalSizeBytes: buildByteSize(321),
      kind: "image",
    });
    expect(attachment).not.toBeNull();
    expect(mediaItemToPart(attachment!)).toMatchObject({
      type: "image",
      media_type: "image/avif",
      media_asset_id: item.media_asset_id,
      filename: item.original_filename,
      original_size_bytes: buildByteSize(321),
    });
  });

  it("keeps the inventory display name on existing audio parts", () => {
    const item = createMockMediaItem({
      media_asset_id: buildMediaAssetId("existing-audio"),
      purpose: "audio",
      content_type: "audio/wav",
      display_name: "recording.wav",
      original_filename: "recording.wav",
      audio_properties: { duration_seconds: 1 },
      image_properties: null,
    });

    const attachment = mediaItemToAttachment(item);
    expect(attachment).not.toBeNull();
    expect(mediaItemToPart(attachment!)).toMatchObject({
      type: "input_audio",
      filename: "recording.wav",
    });
  });

  it("does not turn the display-name fallback into a part filename", () => {
    const imageItem = createMockMediaItem({
      display_name: "image-asset-id",
      original_filename: null,
      media_asset_id: buildMediaAssetId("image-asset-id"),
    });
    const audioItem = createMockMediaItem({
      display_name: "audio-asset-id",
      original_filename: null,
      media_asset_id: buildMediaAssetId("audio-asset-id"),
      purpose: "audio",
      content_type: "audio/wav",
      audio_properties: { duration_seconds: 1 },
      image_properties: null,
    });

    const imageAttachment = mediaItemToAttachment(imageItem);
    const audioAttachment = mediaItemToAttachment(audioItem);
    expect(imageAttachment?.name).toBe("image-asset-id");
    expect(audioAttachment?.name).toBe("audio-asset-id");
    expect(mediaItemToPart(imageAttachment!).filename).toBeNull();
    expect(mediaItemToPart(audioAttachment!).filename).toBeNull();
  });
});
