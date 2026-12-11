import { MEDIA_CONTENT_ENDPOINT_TEMPLATE } from "@/types/api/contracts.gen";
import type { ImagePartResponse, MediaRepresentation } from "@/types/api/types.gen";
import type { MediaAssetId } from "@/types/semantic-types.gen";

export const mediaContentUrl = (mediaAssetId: MediaAssetId, representation: MediaRepresentation): string =>
  `${MEDIA_CONTENT_ENDPOINT_TEMPLATE.replace("{media_asset_id}", encodeURIComponent(mediaAssetId))}?representation=${representation}`;

export const buildImagePartRepresentations = (
  mediaAssetId: MediaAssetId,
): Pick<ImagePartResponse, "display_url" | "full_url" | "download_url"> => ({
  display_url: mediaContentUrl(mediaAssetId, "display"),
  full_url: mediaContentUrl(mediaAssetId, "full"),
  download_url: mediaContentUrl(mediaAssetId, "download"),
});
