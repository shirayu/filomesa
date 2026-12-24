import fs from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { resolveContextSelection } from "@/features/chat/services/requestMessages";
import { HISTORY_MESSAGE_SELECTION } from "@/types/api/contracts.gen";
import type { Message } from "@/types/chat";
import {
  selectProviderContextMessages,
  toProviderRequestPatchMessage,
  toSessionlessChatCompletionMessage,
} from "./providerRequestMessages";

interface InterruptedHistoryFixture {
  interrupted_history: Message[];
  expected: {
    interrupted_history: { all_ids: string[]; last_four_ids: string[]; completed_pair_ids: string[] };
  };
}

// Shared with the backend prompt transformation test, so both sides agree on the same literal IDs.
const fixture: InterruptedHistoryFixture = JSON.parse(
  fs.readFileSync(
    path.resolve(process.cwd(), "frontend/src/features/chat/services/fixtures/chatPromptConfig.cases.json"),
    "utf8",
  ),
);
const history = fixture.interrupted_history;
const expected = fixture.expected.interrupted_history;
const ids = (messages: Message[]) => messages.map((message) => message.id);

describe("interrupted answers in provider context", () => {
  it("drops only failed or aborted answers without output from every collection", () => {
    const kept = selectProviderContextMessages(history);

    expect(ids(kept)).toEqual(expected.all_ids);
    expect(kept.map(toSessionlessChatCompletionMessage).map((message) => message.content)).toEqual([
      "q1",
      "partial",
      "q2",
      "q3",
      "q4",
      "q5",
      "a5",
    ]);
    expect(() => kept.map(toProviderRequestPatchMessage)).not.toThrow();
  });

  it("drops them before history selection", () => {
    expect(ids(resolveContextSelection(history, null).historyMessages)).toEqual(expected.all_ids);
    expect(ids(resolveContextSelection(history, { history_message_count: 4 }).historyMessages)).toEqual(
      expected.last_four_ids,
    );
    expect(
      ids(
        resolveContextSelection(history, {
          history_message_selection: HISTORY_MESSAGE_SELECTION.COMPLETED_USER_ASSISTANT_PAIRS,
        }).historyMessages,
      ),
    ).toEqual(expected.completed_pair_ids);
  });
});
