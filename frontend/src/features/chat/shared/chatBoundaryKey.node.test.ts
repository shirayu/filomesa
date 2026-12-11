import { describe, expect, it } from "vitest";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import {
  CHAT_BOUNDARY_KEYS,
  createChatBoundaryKeyForSessionState,
  createSessionChatBoundaryKey,
} from "./chatBoundaryKey";

describe("chatBoundaryKey", () => {
  it("creates distinct keys for built-in chat boundaries and sessions", () => {
    const sessionKey = createSessionChatBoundaryKey(buildSessionId("session-1"));

    expect(new Set([CHAT_BOUNDARY_KEYS.empty, CHAT_BOUNDARY_KEYS.temp, CHAT_BOUNDARY_KEYS.new, sessionKey]).size).toBe(
      4,
    );
  });

  it("creates namespaced session keys instead of reusing raw session IDs", () => {
    const sessionId = buildSessionId("session-1");

    expect(createSessionChatBoundaryKey(sessionId)).not.toBe(sessionId);
  });

  it("creates current chat boundary keys from session state", () => {
    expect(createChatBoundaryKeyForSessionState({ isTempMode: true })).toBe(CHAT_BOUNDARY_KEYS.temp);
    expect(createChatBoundaryKeyForSessionState({ isTempMode: false })).toBe(CHAT_BOUNDARY_KEYS.new);
    expect(
      createChatBoundaryKeyForSessionState({
        isTempMode: true,
        currentSessionId: buildSessionId("session-1"),
      }),
    ).toBe(createSessionChatBoundaryKey(buildSessionId("session-1")));
  });
});
