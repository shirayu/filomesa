import { describe, expect, it } from "vitest";
import { createTestApiMessage, testMessageId } from "@/features/chat/test-utils";
import type { ChatMessageResponse } from "@/types/api/types.gen";
import { selectActivePathMessages } from "../../selectors";

const message = (id: string, parent_chat_message_id: string | null = null): ChatMessageResponse =>
  createTestApiMessage({ id, role: id.startsWith("a") ? "assistant" : "user", text: id, parent_chat_message_id });

describe("selectActivePathMessages", () => {
  it("returns the active root-to-leaf path in export source order", () => {
    const messages = [
      message("root"),
      message("sibling", "root"),
      message("branch", "root"),
      message("leaf", "branch"),
      message("branch-sibling", "branch"),
    ];

    const result = selectActivePathMessages(messages, testMessageId("leaf"));

    expect(result.map(({ id }) => id)).toEqual([testMessageId("root"), testMessageId("branch"), testMessageId("leaf")]);
    expect(result[0]).toBe(messages[0]);
    expect(result[1]).toBe(messages[2]);
  });

  it.each([
    ["missing active ID", [message("root")], testMessageId("missing")],
    ["internal active ID", [message("root"), message("leaf", "root")], testMessageId("root")],
    ["broken parent chain", [message("leaf", "missing")], testMessageId("leaf")],
    ["cyclic parent chain", [message("a", "b"), message("b", "a")], testMessageId("a")],
    ["duplicate IDs", [message("root"), message("root")], testMessageId("root")],
  ] as const)("rejects %s", (_description, messages, activeLeafId) => {
    expect(() => selectActivePathMessages(messages, activeLeafId)).toThrow();
  });
});
