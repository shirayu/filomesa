import { describe, expect, it, vi } from "vitest";
import { parseMessageId, parsePartId } from "@/types/semantic-types.gen";
import { materializeTempImportMessages, normalizeImportedMessage } from "./chatImportMessages";
import { type ImportedChatMessage, PARENT_CHAT_MESSAGE_ID_MISSING } from "./chatImportSchema";

const uuidV7Mock = vi.hoisted(() => vi.fn());

vi.mock("uuid", async (importOriginal) => ({
  ...(await importOriginal<typeof import("uuid")>()),
  v7: uuidV7Mock,
}));

const createImportedMessage = (
  id: ImportedChatMessage["id"],
  parentChatMessageId: ImportedChatMessage["parent_chat_message_id"] = null,
) =>
  ({
    id,
    role: "user",
    parts: [{ id: parsePartId("44444444-4444-4444-8444-444444444444"), type: "text", text: "message" }],
    session_id: null,
    user_id: null,
    parent_chat_message_id: parentChatMessageId,
    created_at: null,
  }) satisfies ImportedChatMessage;

describe("normalizeImportedMessage", () => {
  it("v2 content-only → parts, text_content is not reconstructed", () => {
    const result = normalizeImportedMessage({ role: "user", content: "Hi" });
    expect(result.parts).toEqual([{ type: "text", text: "Hi" }]);
    expect(result.text_content).toBeUndefined();
  });

  it("v2 metadata key is not mapped (generation_request defaults to null)", () => {
    const result = normalizeImportedMessage({ role: "assistant", content: "Ok", metadata: { model: "gpt-4" } });
    expect(result.generation_request).toBeNull();
  });

  it("v3 parts are preserved, text_content is discarded", () => {
    const parts = [{ type: "text", text: "Hey" }];
    const result = normalizeImportedMessage({ role: "user", text_content: "Hey", parts });
    expect(result.parts).toBe(parts);
    expect(result.text_content).toBeUndefined();
  });

  it("generation_request is preserved from raw data", () => {
    const result = normalizeImportedMessage({
      role: "assistant",
      content: "Ok",
      generation_request: { model: "new" },
      metadata: { model: "old" },
    });
    expect(result.generation_request).toEqual({ model: "new" });
  });

  it("continuation_source_message_id and edited_source_message_id default to null", () => {
    const result = normalizeImportedMessage({ role: "user", content: "Hi" });
    expect(result.continuation_source_message_id).toBeNull();
    expect(result.edited_source_message_id).toBeNull();
  });

  it("existing continuation_source_message_id and edited_source_message_id are preserved", () => {
    const result = normalizeImportedMessage({
      role: "user",
      content: "Hi",
      continuation_source_message_id: "src-1",
      edited_source_message_id: "src-2",
    });
    expect(result.continuation_source_message_id).toBe("src-1");
    expect(result.edited_source_message_id).toBe("src-2");
  });

  it("missing parent_chat_message_id key is marked distinctly from an explicit null", () => {
    const missingKey = normalizeImportedMessage({ role: "user", content: "Hi" });
    expect(missingKey.parent_chat_message_id).toBe(PARENT_CHAT_MESSAGE_ID_MISSING);

    const explicitNull = normalizeImportedMessage({ role: "user", content: "Hi", parent_chat_message_id: null });
    expect(explicitNull.parent_chat_message_id).toBeNull();
  });
});

describe("materializeTempImportMessages", () => {
  it("rejects duplicate existing message IDs instead of reassigning one", () => {
    const duplicateId = "33333333-3333-4333-8333-333333333333";

    const parsedId = parseMessageId(duplicateId);
    expect(() =>
      materializeTempImportMessages([createImportedMessage(parsedId), createImportedMessage(parsedId)]),
    ).toThrow("Duplicate message id found");
  });

  it("keeps existing IDs when a generated temporary ID collides", () => {
    const existingId = parseMessageId("55555555-5555-4555-8555-555555555555");
    const replacementId = parseMessageId("66666666-6666-4666-8666-666666666666");
    uuidV7Mock.mockReset().mockReturnValueOnce(existingId).mockReturnValueOnce(replacementId);

    try {
      const materialized = materializeTempImportMessages([
        createImportedMessage(null),
        createImportedMessage(existingId),
      ]);

      expect(materialized.map((message) => message.id)).toEqual([replacementId, existingId]);
    } finally {
      uuidV7Mock.mockReset();
    }
  });

  it("falls back to the previous message's id when parent_chat_message_id is missing", () => {
    const firstId = parseMessageId("77777777-7777-4777-8777-777777777777");
    const secondId = parseMessageId("88888888-8888-4888-8888-888888888888");

    const first = createImportedMessage(firstId, PARENT_CHAT_MESSAGE_ID_MISSING);
    const second = createImportedMessage(secondId, PARENT_CHAT_MESSAGE_ID_MISSING);

    const materialized = materializeTempImportMessages([first, second]);

    expect(materialized[0].parent_chat_message_id).toBeNull();
    expect(materialized[1].parent_chat_message_id).toBe(firstId);
  });

  it("preserves an explicit null parent_chat_message_id as root even when not the first message", () => {
    const firstId = parseMessageId("99999999-9999-4999-8999-999999999999");
    const secondId = parseMessageId("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa");

    const first = createImportedMessage(firstId, PARENT_CHAT_MESSAGE_ID_MISSING);
    const second = createImportedMessage(secondId, null);

    const materialized = materializeTempImportMessages([first, second]);

    expect(materialized[1].parent_chat_message_id).toBeNull();
  });

  it("remaps a materialized id-less message's own id so later siblings can still be resolved via fallback", () => {
    const replacementId = parseMessageId("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb");
    uuidV7Mock.mockReset().mockReturnValueOnce(replacementId);

    try {
      const first = createImportedMessage(null, null);
      const second = createImportedMessage(
        parseMessageId("cccccccc-cccc-4ccc-8ccc-cccccccccccc"),
        PARENT_CHAT_MESSAGE_ID_MISSING,
      );

      const materialized = materializeTempImportMessages([first, second]);

      expect(materialized[0].id).toBe(replacementId);
      expect(materialized[1].parent_chat_message_id).toBe(replacementId);
    } finally {
      uuidV7Mock.mockReset();
    }
  });
});
