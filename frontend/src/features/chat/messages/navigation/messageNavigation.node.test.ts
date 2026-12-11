import { describe, expect, it } from "vitest";
import { getMessagePosition } from "./messageNavigation";

describe("getMessagePosition", () => {
  it("converts a zero-based index to a one-based position", () => {
    expect(getMessagePosition(0)).toBe(1);
    expect(getMessagePosition(4)).toBe(5);
  });
});
