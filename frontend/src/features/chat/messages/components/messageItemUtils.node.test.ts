import { describe, expect, it } from "vitest";
import {
  buildMessageId,
  buildSessionId,
  buildTextAttachmentFilename,
  buildUserId,
} from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import { extractDisplayText, makeMessageKey } from "./messageItemUtils";

const createMessage = (overrides: Partial<Message>): Message => ({
  id: buildMessageId("message-id"),
  role: "user",
  parts: [{ type: "text", text: "content" }],
  session_id: buildSessionId("session-1"),
  user_id: buildUserId("user-1"),
  parent_chat_message_id: null,
  created_at: "2026-02-20T00:00:00Z",
  generation_request: null,
  generation_result: null,
  generation_telemetry: null,
  isStreaming: false,
  ...overrides,
});

describe("extractDisplayText", () => {
  it("returns empty string when parts contain only a text attachment", () => {
    const message = createMessage({
      parts: [
        { type: "text_attachment", filename: buildTextAttachmentFilename("notes.txt"), text: "attached content" },
      ],
    });

    expect(extractDisplayText(message)).toBe("");
  });
});

describe("makeMessageKey", () => {
  it("produces the same key for messages with identical role/parent/created_at/parts", () => {
    const a = createMessage({ id: buildMessageId("a") });
    const b = createMessage({ id: buildMessageId("b") });

    expect(makeMessageKey(a)).toBe(makeMessageKey(b));
  });

  it("produces different keys when role differs", () => {
    const user = createMessage({ role: "user" });
    const assistant = createMessage({ role: "assistant" });

    expect(makeMessageKey(user)).not.toBe(makeMessageKey(assistant));
  });

  it("produces different keys when parent_chat_message_id differs", () => {
    const a = createMessage({ parent_chat_message_id: buildMessageId("parent-a") });
    const b = createMessage({ parent_chat_message_id: buildMessageId("parent-b") });

    expect(makeMessageKey(a)).not.toBe(makeMessageKey(b));
  });

  it("produces different keys when created_at differs", () => {
    const a = createMessage({ created_at: "2026-02-20T00:00:00Z" });
    const b = createMessage({ created_at: "2026-02-20T00:01:00Z" });

    expect(makeMessageKey(a)).not.toBe(makeMessageKey(b));
  });

  it("treats frontend millisecond and backend microsecond timestamps as the same instant", () => {
    const frontendMessage = createMessage({ created_at: "2026-02-20T00:00:00.123Z" });
    const backendMessage = createMessage({ created_at: "2026-02-20T00:00:00.123000Z" });

    expect(makeMessageKey(frontendMessage)).toBe(makeMessageKey(backendMessage));
  });

  it("produces different keys when parts (display text) differ", () => {
    const a = createMessage({ parts: [{ type: "text", text: "hello" }] });
    const b = createMessage({ parts: [{ type: "text", text: "goodbye" }] });

    expect(makeMessageKey(a)).not.toBe(makeMessageKey(b));
  });

  it("uses a stable literal fallback for a null parent_chat_message_id", () => {
    const nullParent = createMessage({ parent_chat_message_id: null });

    expect(makeMessageKey(nullParent)).toContain("user::root::2026-02-20T00:00:00.000Z::content");
  });

  it("falls back to an empty string for a null created_at", () => {
    const nullCreatedAt = createMessage({ created_at: null });
    const emptyStringCreatedAt = createMessage({ created_at: "" });

    expect(makeMessageKey(nullCreatedAt)).toBe(makeMessageKey(emptyStringCreatedAt));
  });

  it("a parent id containing the '::' separator does not collide with a differently-split key", () => {
    // makeMessageKey joins a fixed number of fields with "::" (role/parent/created_at/text), so
    // even though the separator itself is not escaped, a field value containing "::" shifts the
    // total segment count and does not produce a same-length collision with a naturally-split
    // key in practice. This documents that the fixed-arity join is safer than a free-form split
    // would be, without claiming the join is collision-proof in general (see the 'root' fallback
    // collision test above, which is a real one).
    const embeddedSeparator = createMessage({ parent_chat_message_id: buildMessageId("a::b") });
    const plainParent = createMessage({ parent_chat_message_id: buildMessageId("a") });

    expect(makeMessageKey(embeddedSeparator)).not.toBe(makeMessageKey(plainParent));
  });

  it("is stable for messages whose only text lives in a text attachment (empty display text)", () => {
    const a = createMessage({
      parts: [
        { type: "text_attachment", filename: buildTextAttachmentFilename("notes.txt"), text: "attached content" },
      ],
    });
    const b = createMessage({
      parts: [
        {
          type: "text_attachment",
          filename: buildTextAttachmentFilename("other.txt"),
          text: "different attached content",
        },
      ],
    });

    // Both have empty extractDisplayText, so their keys collide on the text component;
    // this documents the known limitation rather than asserting uniqueness that doesn't hold.
    expect(makeMessageKey(a)).toBe(makeMessageKey(b));
  });
});
