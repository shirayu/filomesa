import { describe, expect, it } from "vitest";
import { parseMessageId } from "@/types/semantic-types.gen";
import { resolveContextSelectionBadge } from "./contextSelectionBadge";

const messageId = parseMessageId("00000000-0000-4000-8000-000000000001");

describe("resolveContextSelectionBadge", () => {
  it("derives the badge from the configured history limit", () => {
    expect(resolveContextSelectionBadge({ message_ids: [] }, { history_message_count: null })).toBeNull();
    expect(resolveContextSelectionBadge({ message_ids: [] }, { history_message_count: 0 })).toEqual({
      mode: "current_only",
    });
    expect(
      resolveContextSelectionBadge(
        { message_ids: [messageId], selected_message_count: 2 },
        { history_message_count: 5 },
      ),
    ).toEqual({ mode: "history", count: 2 });
  });

  it("hides invalid and empty actual history", () => {
    expect(resolveContextSelectionBadge(undefined, { history_message_count: 0 })).toBeNull();
    expect(
      resolveContextSelectionBadge(
        { message_ids: [messageId], selected_message_count: -1 },
        { history_message_count: 5 },
      ),
    ).toBeNull();
    expect(
      resolveContextSelectionBadge({ message_ids: [], selected_message_count: 0 }, { history_message_count: 5 }),
    ).toBeNull();
    expect(resolveContextSelectionBadge({ message_ids: [messageId] }, { history_message_count: 5 })).toBeNull();
  });
});
