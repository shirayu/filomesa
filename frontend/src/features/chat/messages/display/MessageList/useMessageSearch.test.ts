import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import { buildMessageSearchMatches, useMessageSearch } from "./useMessageSearch";

const message = (id: string, text: string): Message => ({
  id: buildMessageId(id),
  role: "user",
  parts: [{ type: "text", text }],
  session_id: null,
  user_id: null,
  parent_chat_message_id: null,
  created_at: "2024-01-01T00:00:00Z",
  generation_request: null,
  generation_result: null,
  generation_telemetry: null,
});

describe("buildMessageSearchMatches", () => {
  it("matches the trimmed query as one case-insensitive substring", () => {
    const matches = buildMessageSearchMatches(
      [message("first", "A red fox and a RED fox"), message("second", "red fox again")],
      "  red fox  ",
    );

    expect(matches).toEqual([
      { messageId: buildMessageId("first"), messageIndex: 0, textIndex: 2 },
      { messageId: buildMessageId("first"), messageIndex: 0, textIndex: 16 },
      { messageId: buildMessageId("second"), messageIndex: 1, textIndex: 0 },
    ]);
  });

  it("does not split a multi-word query into independent terms", () => {
    expect(buildMessageSearchMatches([message("one", "red bird")], "red fox")).toEqual([]);
  });
});

describe("useMessageSearch", () => {
  it("wraps from the last match to the first and back", () => {
    const messages = [message("first", "needle"), message("second", "needle")];
    const { result } = renderHook(() => useMessageSearch(messages));

    act(() => result.current.setQuery("needle"));
    expect(result.current.activeMatchIndex).toBe(0);

    act(() => result.current.goToPrevious());
    expect(result.current.activeMatchIndex).toBe(1);

    act(() => result.current.goToNext());
    expect(result.current.activeMatchIndex).toBe(0);
  });

  it("keeps the query while closed and requests focus when reopened", () => {
    const { result } = renderHook(() => useMessageSearch([]));
    const initialFocusRequestKey = result.current.focusRequestKey;

    act(() => {
      result.current.setQuery("remembered");
      result.current.open();
      result.current.close();
      result.current.open();
    });

    expect(result.current.query).toBe("remembered");
    expect(result.current.isOpen).toBe(true);
    expect(result.current.focusRequestKey).toBe(initialFocusRequestKey + 2);
  });
});
