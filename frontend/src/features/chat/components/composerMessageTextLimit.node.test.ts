import { describe, expect, it } from "vitest";
import { trustedByteSize } from "@/types/semantic-types.gen";
import { getComposerMessageTextLimitStatus } from "./composerMessageTextLimit";

describe("getComposerMessageTextLimitStatus", () => {
  it("blocks body-only text over the configured limit and returns user feedback", () => {
    expect(getComposerMessageTextLimitStatus("six bytes", [], trustedByteSize(5), false, "too large")).toEqual({
      exceedsLimit: true,
      validationMessage: "too large",
    });
  });
});
