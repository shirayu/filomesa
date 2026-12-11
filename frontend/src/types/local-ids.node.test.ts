import { describe, expect, it } from "vitest";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import { type ClientAttachmentId, createClientAttachmentId, trustedClientAttachmentId } from "@/types/local-ids";
import type { SessionId } from "@/types/semantic-types.gen";

describe("local identifiers", () => {
  it("creates string-compatible client attachment identifiers", () => {
    const id = createClientAttachmentId();

    expect(typeof id).toBe("string");
    expect(id.length).toBeGreaterThan(0);
  });

  it("keeps local attachment IDs separate from semantic UUID IDs at compile time", () => {
    const clientAttachmentId = trustedClientAttachmentId("client-attachment-1");
    const sessionId = buildSessionId();
    const stringValue: string = clientAttachmentId;

    // @ts-expect-error SessionId must not be assignable to ClientAttachmentId.
    const invalidClientAttachmentId: ClientAttachmentId = sessionId;
    // @ts-expect-error ClientAttachmentId must not be assignable to SessionId.
    const invalidSessionId: SessionId = clientAttachmentId;

    expect([stringValue, invalidClientAttachmentId, invalidSessionId]).toEqual([
      clientAttachmentId,
      sessionId,
      clientAttachmentId,
    ]);
  });
});
