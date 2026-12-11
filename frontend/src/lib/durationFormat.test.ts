import { describe, expect, it } from "vitest";
import { trustedDurationMilliseconds } from "@/types/semantic-types.gen";
import { formatElapsed, formatSeconds } from "./durationFormat";

describe("duration formatting", () => {
  it("formats elapsed time using milliseconds as the input unit", () => {
    expect(formatElapsed(trustedDurationMilliseconds(61000))).toBe("01:01");
    expect(formatSeconds(trustedDurationMilliseconds(1500))).toBe("1.50s");
  });
});
