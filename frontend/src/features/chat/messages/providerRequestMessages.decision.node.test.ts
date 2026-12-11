import fs from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { buildMediaAssetId, buildMessageId } from "@/test/utils/semantic-type-builders";
import type { DecisionInputPart, DecisionOutputPart } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import {
  excludeDecisionMessages,
  ProviderRequestContentError,
  toProviderRequestPatchMessage,
  toSessionlessChatCompletionMessage,
} from "./providerRequestMessages";

interface SummaryExample {
  name: string;
  input: DecisionInputPart;
  output: DecisionOutputPart;
}

// Display examples are shared with the copy tests; none of their text may reach a provider payload.
const examples: SummaryExample[] = JSON.parse(
  fs.readFileSync(path.resolve(process.cwd(), "tests/fixtures/decision_summary/examples.json"), "utf8"),
);

const message = (role: Message["role"], part: Message["parts"][number]): Message => ({
  id: buildMessageId("decision-message"),
  role,
  parts: [part],
  session_id: null,
  user_id: null,
  parent_chat_message_id: null,
  created_at: "2026-02-20T00:00:00Z",
});

const textMessage = (role: Message["role"], text: string): Message => ({
  ...message(role, { type: "text", text }),
  parts: [{ type: "text", text }],
});

describe("Decision parts in provider request mappers", () => {
  it.each(examples)("collection drops Decision messages and keeps ordinary chat: $name", (example) => {
    const chatUser = textMessage("user", "hello");
    const chatAssistant = textMessage("assistant", "hi");

    const kept = excludeDecisionMessages([
      chatUser,
      message("user", example.input),
      message("assistant", example.output),
      chatAssistant,
    ]);

    expect(kept).toEqual([chatUser, chatAssistant]);
    expect(kept.map(toSessionlessChatCompletionMessage)).toEqual([
      { role: "user", content: "hello" },
      { role: "assistant", content: "hi" },
    ]);
  });

  it("drops a Decision message together with its other parts", () => {
    const withImage: Message = {
      ...message("user", examples[0].input),
      parts: [
        { type: "text", text: "see image" },
        { type: "image", media_asset_id: buildMediaAssetId("asset-1"), media_type: "image/png" },
        examples[0].input,
      ],
    };

    expect(excludeDecisionMessages([withImage])).toEqual([]);
  });

  it.each(examples)("the mappers no longer project Decision parts to text: $name", (example) => {
    expect(() => toSessionlessChatCompletionMessage(message("user", example.input))).toThrow(
      ProviderRequestContentError,
    );
    expect(() => toProviderRequestPatchMessage(message("user", example.input))).toThrow(ProviderRequestContentError);
    expect(() => toProviderRequestPatchMessage(message("assistant", example.output))).toThrow(
      ProviderRequestContentError,
    );
  });
});
