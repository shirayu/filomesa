import { zAuthSettingsResponse, zLiteLlmCatalogSettings, zSystemSettingsResponse } from "@/types/api/zod.gen";

// The generated response schema carries the Python default, so the frontend keeps no copy of the value.
export const ACCESS_SESSION_EXPIRE_SECONDS_DEFAULT =
  zAuthSettingsResponse.shape.access_session_expire_seconds.parse(undefined);

/** Shipped system media cleanup policy, from the generated response schema (no frontend copy of the mode). */
export const MEDIA_CLEANUP_POLICY_DEFAULT = zSystemSettingsResponse.shape.media_cleanup_policy.parse(undefined);

/** Shipped LLM catalog settings, from the generated schema. */
export const LLM_CATALOG_DEFAULT = zLiteLlmCatalogSettings.parse({});
