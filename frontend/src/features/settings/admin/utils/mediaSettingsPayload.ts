import type { MediaSettings, SystemSettingsResponse } from "@/types/api/types.gen";
import { parseByteSize } from "@/types/semantic-types.gen";

export function buildMediaSettingsRequest(
  settings: SystemSettingsResponse,
  overrides: MediaSettings = {},
): MediaSettings {
  const media = settings.media;
  const base: MediaSettings = {
    client_image_resize_policy: media.client_image_resize_policy,
    client_image_resize_max_side_px: media.client_image_resize_max_side_px,
    client_image_resize_max_bytes: parseByteSize(media.client_image_resize_max_bytes),
    client_image_resize_avif_quality_ratio: media.client_image_resize_avif_quality_ratio,
    small_image_quality_threshold_bytes: parseByteSize(media.small_image_quality_threshold_bytes),
    small_image_quality: media.small_image_quality,
    message_text_max_bytes: parseByteSize(media.message_text_max_bytes),
  };

  return { ...base, ...overrides };
}
