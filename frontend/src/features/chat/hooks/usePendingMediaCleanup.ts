import { useCallback } from "react";
import { deletePendingMedia } from "@/features/chat/services/imageAttachmentService";
import { getApiBaseUrl } from "@/lib/apiBaseUrl";
import { readCsrfCookieValue } from "@/lib/cookies";
import {
  AUTH_CSRF_HEADER_NAME,
  MAX_PENDING_DELETE_KEYS,
  MEDIA_PENDING_DELETE_ENDPOINT,
} from "@/types/api/contracts.gen";
import type { MediaPendingDeleteRequest } from "@/types/api/types.gen";
import type { MediaAssetId } from "@/types/semantic-types.gen";

/**
 * Best-effort delete pending media keys via the API client.
 * Errors are silently ignored — callers must not depend on success.
 */
async function deletePendingKeysAsync(keys: readonly MediaAssetId[]): Promise<void> {
  await deletePendingMedia(keys);
}

/**
 * Best-effort delete pending media keys during page lifecycle teardown.
 * SDK calls cannot request keepalive, so this raw fetch is intentionally scoped
 * to unload cleanup.
 */
function flushPendingDeleteKeys(keys: readonly MediaAssetId[]): void {
  if (keys.length === 0 || typeof fetch === "undefined") return;
  const csrfToken = readCsrfCookieValue();
  if (!csrfToken) return;

  const uniqueKeys = [...new Set(keys)];
  const url = `${getApiBaseUrl()}${MEDIA_PENDING_DELETE_ENDPOINT}`;
  for (let offset = 0; offset < uniqueKeys.length; offset += MAX_PENDING_DELETE_KEYS) {
    const body: MediaPendingDeleteRequest = {
      media_asset_ids: uniqueKeys.slice(offset, offset + MAX_PENDING_DELETE_KEYS),
    };
    // lint: raw-api-call-exempt - unload cleanup requires keepalive fetch with CSRF header
    void fetch(url, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        [AUTH_CSRF_HEADER_NAME]: csrfToken,
      },
      credentials: "include",
      keepalive: true,
      body: JSON.stringify(body),
    }).catch(() => {
      // Pending cleanup is deliberately best effort.
    });
  }
}

/**
 * Hook providing best-effort pending media cleanup helpers.
 * Failures are always silenced — never block user-facing operations.
 */
export function usePendingMediaCleanup() {
  const deletePendingKeys = useCallback(async (keys: readonly MediaAssetId[]): Promise<void> => {
    await deletePendingKeysAsync(keys);
  }, []);

  return { deletePendingKeys, flushPendingDeleteKeys };
}
