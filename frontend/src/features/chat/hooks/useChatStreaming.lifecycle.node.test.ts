import { describe, expect, it } from "vitest";
import { buildMessageId, buildSessionId } from "@/test/utils/semantic-type-builders";
import { createInitialGenerationData, resolveInitialContextSelection } from "./useChatStreaming.lifecycle";

describe("createInitialGenerationData context selection", () => {
  it.each([
    { message_ids: [buildMessageId("history-1"), buildMessageId("history-2")] },
    { message_ids: [buildMessageId("history-2")] },
    { message_ids: [] },
  ])("keeps ordered message IDs in the generation snapshot", (contextSelection) => {
    expect(createInitialGenerationData(null, {}, null, null, contextSelection).generation_request).toMatchObject({
      context_selection: contextSelection,
    });
  });
});

it("leaves saved-chat context selection for the backend metadata frame", () => {
  const contextSelection = { message_ids: [buildMessageId("saved-history")] };
  expect(resolveInitialContextSelection(buildSessionId("saved-session"), contextSelection)).toBeUndefined();
  expect(resolveInitialContextSelection(undefined, contextSelection)).toEqual(contextSelection);
});
