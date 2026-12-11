import { describe, expect, it } from "vitest";
import { buildMediaAssetId, buildTextAttachmentFilename } from "@/test/utils/semantic-type-builders";
import { CLIENT_ERROR_CODE } from "@/types/errors";
import { normalizeTitleRequest, selectTitleContext } from "./titleGenerationRequest";
import { buildMessage } from "./titleGenerationService.test.utils";

describe("normalizeTitleRequest diagnostic context", () => {
  it("records the empty input count", () => {
    expect(() => normalizeTitleRequest([], "prompt", "default", false, undefined, 3000)).toThrowError(
      expect.objectContaining({
        code: CLIENT_ERROR_CODE.TITLE_GENERATION_MESSAGES_REQUIRED,
        context: { messageCount: 0 },
      }),
    );
  });

  it("records the input and filtered counts when filtering removes every message", () => {
    expect(() =>
      normalizeTitleRequest(
        [buildMessage({ id: "blank-1", text: "   " }), buildMessage({ id: "blank-2", text: "\t" })],
        "prompt",
        "default",
        false,
        undefined,
        3000,
      ),
    ).toThrowError(
      expect.objectContaining({
        code: CLIENT_ERROR_CODE.TITLE_GENERATION_MESSAGES_REQUIRED,
        context: { messageCount: 2, filteredMessageCount: 0 },
      }),
    );
  });

  it("budgets only filtered history and leaves the custom prompt outside the context limit", () => {
    const prompt = "P".repeat(100);
    const normalized = normalizeTitleRequest(
      [buildMessage({ text: "Q".repeat(100) })],
      prompt,
      "default",
      false,
      undefined,
      75,
    );
    expect(normalized.historyMessages[0].parts).toEqual([
      { type: "text", text: `${"Q".repeat(30)}[...omitted...]${"Q".repeat(30)}` },
    ]);
    expect(normalized.requestMessages.at(-1)?.parts).toEqual([{ type: "text", text: prompt }]);
  });
});

describe("selectTitleContext", () => {
  const message = (role: "user" | "assistant", text: string) => buildMessage({ role, text });
  const textParts = (messages: ReturnType<typeof message>[]) =>
    messages.map((item) => ({ role: item.role, parts: item.parts }));

  it.each([30, 74, 75.5])("rejects invalid builder limits (%s)", (limit) => {
    expect(() => selectTitleContext([message("user", "text")], limit)).toThrow(RangeError);
  });

  it("preserves all roles, parts, content, and order when within budget", () => {
    const input = [message("user", "abc"), message("assistant", "def")];
    expect(selectTitleContext(input, 100)).toEqual(input);
  });

  it("keeps both ends of one long message and charges the omission marker", () => {
    expect(textParts(selectTitleContext([message("user", "0123456789".repeat(10))], 75))).toEqual([
      {
        role: "user",
        parts: [{ type: "text", text: `${"0123456789".repeat(3)}[...omitted...]${"0123456789".repeat(3)}` }],
      },
    ]);
  });

  it("splits an over-budget first and latest user message evenly without a marker message", () => {
    expect(
      textParts(selectTitleContext([message("user", "a".repeat(100)), message("user", "b".repeat(100))], 100)),
    ).toEqual([
      { role: "user", parts: [{ type: "text", text: `${"a".repeat(18)}[...omitted...]${"a".repeat(17)}` }] },
      { role: "user", parts: [{ type: "text", text: `${"b".repeat(18)}[...omitted...]${"b".repeat(17)}` }] },
    ]);
  });

  it("preserves first and latest user text at the minimum limit after reserving an omission marker", () => {
    const selected = selectTitleContext(
      [
        message("user", "A".repeat(100)),
        message("assistant", "S".repeat(200)),
        message("user", "B".repeat(100)),
        message("user", "C".repeat(100)),
      ],
      75,
    );
    expect(textParts(selected)).toEqual([
      { role: "user", parts: [{ type: "text", text: `${"A".repeat(8)}[...omitted...]${"A".repeat(7)}` }] },
      { role: "user", parts: [{ type: "text", text: "[...omitted...]" }] },
      { role: "user", parts: [{ type: "text", text: `${"C".repeat(8)}[...omitted...]${"C".repeat(7)}` }] },
    ]);
  });

  it("uses remaining budget for assistant messages after user turns", () => {
    expect(
      textParts(
        selectTitleContext(
          [message("user", "D".repeat(10)), message("assistant", "E".repeat(100)), message("user", "F".repeat(10))],
          75,
        ),
      ),
    ).toEqual([
      { role: "user", parts: [{ type: "text", text: "D".repeat(10) }] },
      { role: "assistant", parts: [{ type: "text", text: `${"E".repeat(20)}[...omitted...]${"E".repeat(20)}` }] },
      { role: "user", parts: [{ type: "text", text: "F".repeat(10) }] },
    ]);
  });

  it("counts attachment text while preserving its filename", () => {
    const attachment = {
      type: "text_attachment",
      filename: buildTextAttachmentFilename("a.txt"),
      text: "H".repeat(200),
    };
    const input = buildMessage({ role: "user", parts: [{ type: "text", text: "G".repeat(10) }, attachment] });
    expect(selectTitleContext([input], 100)[0].parts).toEqual([
      { type: "text", text: "G".repeat(10) },
      { type: "text_attachment", filename: "a.txt", text: `${"H".repeat(38)}[...omitted...]${"H".repeat(37)}` },
    ]);
  });

  it("counts Unicode code points and does not split a surrogate pair", () => {
    expect(selectTitleContext([message("user", "😀".repeat(100))], 75)[0].parts).toEqual([
      { type: "text", text: `${"😀".repeat(30)}[...omitted...]${"😀".repeat(30)}` },
    ]);
  });

  it("preserves media parts while dropping text parts after the allocation is exhausted", () => {
    const image = { type: "image", media_asset_id: buildMediaAssetId("image-asset"), media_type: "image/png" };
    const input = buildMessage({
      role: "user",
      parts: [{ type: "text", text: "I".repeat(100) }, image, { type: "text", text: "J".repeat(10) }],
    });
    expect(selectTitleContext([input], 75)[0].parts).toEqual([
      { type: "text", text: `${"I".repeat(30)}[...omitted...]${"I".repeat(30)}` },
      image,
    ]);
  });

  it("uses the full budget for a history without user messages", () => {
    expect(selectTitleContext([message("assistant", "K".repeat(100))], 75)[0].parts).toEqual([
      { type: "text", text: `${"K".repeat(30)}[...omitted...]${"K".repeat(30)}` },
    ]);
  });

  it("handles the minimum configured scale with literal head and tail lengths", () => {
    expect(selectTitleContext([message("user", "a".repeat(5000)), message("user", "b".repeat(5000))], 1000)).toEqual([
      message("user", `${"a".repeat(243)}[...omitted...]${"a".repeat(242)}`),
      message("user", `${"b".repeat(243)}[...omitted...]${"b".repeat(242)}`),
    ]);
  });
});
