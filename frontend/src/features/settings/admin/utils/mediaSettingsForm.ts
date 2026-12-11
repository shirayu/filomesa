import type { z } from "zod";
import type { MediaSettingsResponse } from "@/types/api/types.gen";
import { zMediaSettings, zMediaSettingsResponse } from "@/types/api/zod.gen";
import { parseByteSize } from "@/types/semantic-types.gen";

export const mediaSettingsSchema = zMediaSettings;

export type MediaSettingsFormData = z.input<typeof mediaSettingsSchema>;
export type MediaSettingsSubmitData = z.output<typeof mediaSettingsSchema>;

export const formValuesFromMedia = (media: MediaSettingsResponse): MediaSettingsFormData => ({
  client_image_resize_policy: media.client_image_resize_policy,
  client_image_resize_max_side_px: media.client_image_resize_max_side_px,
  client_image_resize_max_bytes: parseByteSize(media.client_image_resize_max_bytes),
  client_image_resize_avif_quality_ratio: media.client_image_resize_avif_quality_ratio,
  small_image_quality_threshold_bytes: parseByteSize(media.small_image_quality_threshold_bytes),
  small_image_quality: media.small_image_quality,
  message_text_max_bytes: parseByteSize(media.message_text_max_bytes),
});

/** Shipped defaults, taken from the generated response schema (sourced from the Python contract). */
export const mediaSettingsDefaults: MediaSettingsFormData = formValuesFromMedia(zMediaSettingsResponse.parse({}));
