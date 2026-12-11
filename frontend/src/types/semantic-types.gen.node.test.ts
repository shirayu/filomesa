import { describe, expect, it } from "vitest";
import { buildMessageId, buildSessionId } from "@/test/utils/semantic-type-builders";
import {
  InvalidWireModelIdError,
  type MessageId,
  type PartId,
  parsePartId,
  parseWireModelId,
  type SessionId,
} from "./semantic-types.gen";

// Fixed compile-time check that brand identities stay distinct across semantic identifiers.
// This test never needs editing when a new identifier is added to the policy: runtime
// validation for each generated parseXXX/trustedXXX is covered by the Python generator tests
// (tests/unit/scripts/test_semantic_types_policy.py), not per-function tests here.
describe("semantic identifiers", () => {
  it("keeps identifier families distinct at compile time", () => {
    const sessionId: SessionId = buildSessionId();
    const messageId: MessageId = buildMessageId();
    const partId: PartId = parsePartId("00000000-0000-4000-8000-000000000006");
    // @ts-expect-error MessageId must not be assignable to SessionId.
    const invalidSessionId: SessionId = messageId;
    // @ts-expect-error SessionId must not be assignable to MessageId.
    const invalidMessageId: MessageId = sessionId;
    // @ts-expect-error PartId must not be assignable to MessageId.
    const invalidPartId: MessageId = partId;

    expect([invalidSessionId, invalidMessageId, invalidPartId]).toEqual([messageId, sessionId, partId]);
  });

  it("parses public model wire references with ModelIdentifier-compatible rules", () => {
    expect(parseWireModelId("gpt-4o")).toBe("gpt-4o");
    expect(parseWireModelId("openai/gpt-4o")).toBe("openai/gpt-4o");
    expect(parseWireModelId("local/primary/gemma:Q4")).toBe("local/primary/gemma:Q4");

    for (const value of ["", " openai/gpt-4o", "openai /gpt-4o", "default/gpt-4o", "__default__/gpt-4o", "openai/"]) {
      expect(() => parseWireModelId(value)).toThrow(InvalidWireModelIdError);
    }
    expect(() => parseWireModelId("openai/gpt\u0000")).toThrow(InvalidWireModelIdError);
  });
});
