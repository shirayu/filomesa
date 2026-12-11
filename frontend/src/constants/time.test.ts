import { describe, expect, it } from "vitest";
import {
  MINUTES_PER_DAY,
  MINUTES_PER_HOUR,
  MS_PER_MINUTE,
  MS_PER_SECOND,
  SECONDS_PER_HOUR,
  SECONDS_PER_MINUTE,
} from "./time";

describe("time units", () => {
  it("defines the millisecond, second, minute, hour, and day conversions", () => {
    expect({
      MS_PER_SECOND,
      MS_PER_MINUTE,
      SECONDS_PER_MINUTE,
      SECONDS_PER_HOUR,
      MINUTES_PER_HOUR,
      MINUTES_PER_DAY,
    }).toEqual({
      MS_PER_SECOND: 1000,
      MS_PER_MINUTE: 60000,
      SECONDS_PER_MINUTE: 60,
      SECONDS_PER_HOUR: 3600,
      MINUTES_PER_HOUR: 60,
      MINUTES_PER_DAY: 1440,
    });
  });
});
