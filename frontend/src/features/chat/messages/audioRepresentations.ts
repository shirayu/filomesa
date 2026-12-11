import type { InputAudioPartResponse } from "@/types/api/types.gen";
import { mediaContentUrl } from "./imageRepresentations";

export const buildAudioPartRepresentations = (
  mediaAssetId: InputAudioPartResponse["media_asset_id"],
): Pick<InputAudioPartResponse, "display_url" | "full_url" | "download_url"> => ({
  display_url: mediaContentUrl(mediaAssetId, "display"),
  full_url: mediaContentUrl(mediaAssetId, "full"),
  download_url: mediaContentUrl(mediaAssetId, "download"),
});
