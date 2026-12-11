import { useMemo } from "react";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type { UserSettingResponse } from "@/types/api/types.gen";
import { parseByteSize } from "@/types/semantic-types.gen";
import type { ClientImageResizeStrategy } from "./internal/imageResize";

export function useClientImageResizeStrategy(
  setting: Pick<
    UserSettingResponse,
    "client_image_resize_max_side_px" | "client_image_resize_max_bytes" | "client_image_resize_avif_quality_ratio"
  >,
): ClientImageResizeStrategy {
  const {
    client_image_resize_max_side_px: maxSidePx,
    client_image_resize_max_bytes: maxBytes,
    client_image_resize_avif_quality_ratio: avifQualityRatio,
  } = setting;
  return useMemo(
    () => ({
      maxSidePx: maxSidePx ?? USER_SETTING_DEFAULTS.client_image_resize_max_side_px,
      maxBytes: parseByteSize(maxBytes ?? USER_SETTING_DEFAULTS.client_image_resize_max_bytes),
      avifQualityRatio: avifQualityRatio ?? USER_SETTING_DEFAULTS.client_image_resize_avif_quality_ratio,
    }),
    [maxSidePx, maxBytes, avifQualityRatio],
  );
}
