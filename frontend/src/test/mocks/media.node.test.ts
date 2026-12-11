import { describe, expect, it } from "vitest";
import {
  createApiFailure,
  createApiSuccess,
  createMockMediaItem,
  createMockMediaListResponse,
  createMockMediaReference,
} from "./media";

describe("media test factories", () => {
  it("create complete API fixtures with literal contract defaults", () => {
    const item = createMockMediaItem();
    const response = createMockMediaListResponse();
    const reference = createMockMediaReference();

    expect(item).toMatchObject({
      status: "unreferenced",
      state: "persistent",
      purpose: "vision",
      display_name: "test-image.png",
      content_type: "image/png",
      variants: [],
    });
    expect(response).toMatchObject({ next_cursor: null, items: [item] });
    expect(reference).toMatchObject({ session_title: "Test session", message_role: "user" });
  });

  it("keeps defaults when overrides target a different field", () => {
    const item = createMockMediaItem({ display_name: "override.png" });
    const response = createMockMediaListResponse({ next_cursor: "next-page" });

    expect(item.display_name).toBe("override.png");
    expect(item.content_type).toBe("image/png");
    expect(response.next_cursor).toBe("next-page");
    expect(response.summary.total_variants_count).toBe(0);
  });

  it("models successful and failed SDK responses with transport fields", () => {
    const success = createApiSuccess({ ok: true });
    const failure = createApiFailure("storage unavailable");

    expect(success).toMatchObject({ data: { ok: true }, error: undefined });
    expect(success.request).toBeInstanceOf(Request);
    expect(success.response).toBeInstanceOf(Response);
    expect(failure).toMatchObject({ data: undefined, error: { detail: "storage unavailable" } });
    expect(failure.response.status).toBe(500);
  });
});
