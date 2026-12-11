import { describe, expect, it } from "vitest";
import { buildClientAttachmentId, buildMediaAssetId } from "@/test/utils/semantic-type-builders";
import type { RenderableImagePart } from "@/types/chat";
import { pendingEditAttachmentKey, resolveEditAttachmentOrder } from "./editAttachmentOrder";

const imagePart = (asset: string): RenderableImagePart => ({
  type: "image",
  media_type: "image/png",
  media_asset_id: buildMediaAssetId(asset),
  display_url: `/${asset}.png`,
  full_url: `/${asset}.png`,
  download_url: `/${asset}.png`,
});

const clientId = (value: string) => buildClientAttachmentId(value);

describe("resolveEditAttachmentOrder", () => {
  it("rejects an order entry whose key is not present in the current candidates", () => {
    expect(() =>
      resolveEditAttachmentOrder(
        [{ key: pendingEditAttachmentKey("image", clientId("client-a")), kind: "image" }],
        [],
        new Map([[pendingEditAttachmentKey("image", clientId("client-b")), imagePart("image-b")]]),
      ),
    ).toThrow("EDIT_ATTACHMENT_ORDER_UNKNOWN_KEY");
  });

  it("rejects candidates that are not represented by the order", () => {
    expect(() =>
      resolveEditAttachmentOrder(
        [{ key: pendingEditAttachmentKey("image", clientId("client-a")), kind: "image" }],
        [],
        new Map([
          [pendingEditAttachmentKey("image", clientId("client-a")), imagePart("image-a")],
          [pendingEditAttachmentKey("image", clientId("client-b")), imagePart("image-b")],
        ]),
      ),
    ).toThrow("EDIT_ATTACHMENT_ORDER_UNPLACED_PART");
  });

  it("rejects a key whose declared kind does not match its resolved part", () => {
    expect(() =>
      resolveEditAttachmentOrder(
        [{ key: pendingEditAttachmentKey("audio", clientId("client-a")), kind: "audio" }],
        [],
        new Map([[pendingEditAttachmentKey("audio", clientId("client-a")), imagePart("image-a")]]),
      ),
    ).toThrow("EDIT_ATTACHMENT_ORDER_KIND_MISMATCH");
  });
});
