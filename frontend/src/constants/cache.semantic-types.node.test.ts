import { describe, expect, it } from "vitest";
import { buildMediaAssetId, buildSessionId } from "@/test/utils/semantic-type-builders";
import { CACHE_KEYS } from "./cache";

describe("CACHE_KEYS semantic identifier contracts", () => {
  it("requires SessionId brands for chat and workflow session-scoped keys", () => {
    const sessionId = buildSessionId();
    const rawSessionId = "00000000-0000-4000-8000-000000000001";
    const mediaAssetId = buildMediaAssetId();

    expect(CACHE_KEYS.CHAT_HISTORY(sessionId)).toEqual(["chat", "history", sessionId]);
    expect(CACHE_KEYS.WORKFLOW_EXECUTION_HISTORY_BASE(sessionId)).toEqual(["workflow", "execution-history", sessionId]);
    expect(CACHE_KEYS.WORKFLOW_EXECUTION_HISTORY(sessionId)).toEqual(["workflow", "execution-history", sessionId, {}]);

    // @ts-expect-error CHAT_HISTORY must not accept unparsed wire strings.
    expect(CACHE_KEYS.CHAT_HISTORY(rawSessionId)).toEqual(["chat", "history", rawSessionId]);
    // @ts-expect-error CHAT_HISTORY must not accept another semantic identifier brand.
    expect(CACHE_KEYS.CHAT_HISTORY(mediaAssetId)).toEqual(["chat", "history", mediaAssetId]);
    // @ts-expect-error WORKFLOW_EXECUTION_HISTORY_BASE must not accept unparsed wire strings.
    expect(CACHE_KEYS.WORKFLOW_EXECUTION_HISTORY_BASE(rawSessionId)).toEqual([
      "workflow",
      "execution-history",
      rawSessionId,
    ]);
    // @ts-expect-error WORKFLOW_EXECUTION_HISTORY must not accept another semantic identifier brand.
    expect(CACHE_KEYS.WORKFLOW_EXECUTION_HISTORY(mediaAssetId)).toEqual([
      "workflow",
      "execution-history",
      mediaAssetId,
      {},
    ]);
  });

  it("requires MediaAssetId brands for media reference keys", () => {
    const mediaAssetId = buildMediaAssetId();
    const rawMediaAssetId = "00000000-0000-4000-8000-000000000007";
    const sessionId = buildSessionId();

    expect(CACHE_KEYS.MEDIA_REFERENCES(mediaAssetId)).toEqual(["media-references", mediaAssetId]);

    // @ts-expect-error MEDIA_REFERENCES must not accept unparsed wire strings.
    expect(CACHE_KEYS.MEDIA_REFERENCES(rawMediaAssetId)).toEqual(["media-references", rawMediaAssetId]);
    // @ts-expect-error MEDIA_REFERENCES must not accept another semantic identifier brand.
    expect(CACHE_KEYS.MEDIA_REFERENCES(sessionId)).toEqual(["media-references", sessionId]);
  });
});
