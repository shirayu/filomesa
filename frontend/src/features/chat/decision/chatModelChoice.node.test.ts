import { describe, expect, it } from "vitest";
import {
  decisionInputMessage as input,
  decisionOutputMessage as output,
  chatTextMessage as text,
} from "@/features/chat/test-utils/decisionMessages";
import { COMPOSER_KIND, classifyLoadedContent, isBranchExtension, lastDecisionInputModel } from "./chatModelChoice";

describe("classifyLoadedContent", () => {
  it("has no kind for an empty session", () => {
    expect(classifyLoadedContent([])).toBeNull();
  });
  it("classifies ordinary text as chat", () => {
    expect(classifyLoadedContent([text("a", null)])).toBe(COMPOSER_KIND.CHAT);
  });
  it("classifies an input-only tail and a full pair as Decision", () => {
    expect(classifyLoadedContent([input("a", "m/one", null)])).toBe(COMPOSER_KIND.DECISION);
    expect(classifyLoadedContent([input("a", "m/one", null), output("b", "m/one", "a")])).toBe(COMPOSER_KIND.DECISION);
  });
});

describe("lastDecisionInputModel", () => {
  it("uses the last input in root-to-tail order, not the last output", () => {
    const branch = [
      input("a", "m/one", null),
      output("b", "m/one", "a"),
      input("c", "m/two", "b"),
      output("d", "m/other", "c"),
    ];
    expect(lastDecisionInputModel(branch)).toBe("m/two");
  });
  it("uses an input-only tail", () => {
    expect(
      lastDecisionInputModel([input("a", "m/one", null), output("b", "m/one", "a"), input("c", "m/three", "b")]),
    ).toBe("m/three");
  });
  it("is null without any input", () => {
    expect(lastDecisionInputModel([text("a", null)])).toBeNull();
    expect(lastDecisionInputModel([])).toBeNull();
  });
});

describe("isBranchExtension", () => {
  it("accepts an append and rejects first load, truncation and a sibling switch", () => {
    expect(isBranchExtension(["a", "b"], ["a", "b", "c"])).toBe(true);
    expect(isBranchExtension([], ["a"])).toBe(false);
    expect(isBranchExtension(["a", "b"], ["a"])).toBe(false);
    expect(isBranchExtension(["a", "b"], ["a", "x"])).toBe(false);
  });
});
