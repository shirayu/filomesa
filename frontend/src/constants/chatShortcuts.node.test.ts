import { describe, expect, it } from "vitest";
import { CHAT_SHORTCUT_DEFINITIONS } from "./chatShortcuts";

describe("CHAT_SHORTCUT_DEFINITIONS", () => {
  it("does not collide with the existing Ctrl/Cmd+Shift+ArrowDown scrollToLatest shortcut", () => {
    const jumpToNext = CHAT_SHORTCUT_DEFINITIONS.find((d) => d.descriptionKey === "chat.shortcuts.jumpToNextMessage");
    const scrollToLatest = CHAT_SHORTCUT_DEFINITIONS.find((d) => d.descriptionKey === "chat.shortcuts.scrollToLatest");
    expect(jumpToNext?.variants.every((v) => v.shiftKey !== true)).toBe(true);
    expect(scrollToLatest?.variants.every((v) => v.shiftKey === true)).toBe(true);
  });

  it("allows stopping streaming via Escape while focus stays in an editable element (e.g. the composer textarea)", () => {
    const stopStreaming = CHAT_SHORTCUT_DEFINITIONS.find((d) => d.descriptionKey === "chat.shortcuts.stopStreaming");
    expect(stopStreaming?.variants.every((v) => v.allowInEditable === true)).toBe(true);
  });
});
