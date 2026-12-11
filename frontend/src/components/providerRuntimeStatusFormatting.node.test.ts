import { describe, expect, it } from "vitest";
import { formatRelativeTime } from "./providerRuntimeStatusFormatting";

const NOW_MS = Date.parse("2026-07-11T00:00:00Z");

// Independently-authored fixture: these values capture the display contract
// rather than deriving expected output from the formatter's unit selection.
const boundaryCases = [
  { label: "59 seconds", elapsedMs: 59_000, past: "59 seconds ago", future: "in 59 seconds" },
  { label: "60 seconds", elapsedMs: 60_000, past: "1 minute ago", future: "in 1 minute" },
  { label: "59 minutes 59 seconds", elapsedMs: 3_599_000, past: "59 minutes ago", future: "in 59 minutes" },
  { label: "60 minutes", elapsedMs: 3_600_000, past: "1 hour ago", future: "in 1 hour" },
  {
    label: "23 hours 59 minutes 59 seconds",
    elapsedMs: 86_399_000,
    past: "23 hours ago",
    future: "in 23 hours",
  },
  { label: "24 hours", elapsedMs: 86_400_000, past: "1 day ago", future: "in 1 day" },
  {
    label: "29 days 23 hours 59 minutes 59 seconds",
    elapsedMs: 2_591_999_000,
    past: "29 days ago",
    future: "in 29 days",
  },
  { label: "30 days", elapsedMs: 2_592_000_000, past: "1 month ago", future: "in 1 month" },
  {
    label: "359 days 23 hours 59 minutes 59 seconds",
    elapsedMs: 31_103_999_000,
    past: "11 months ago",
    future: "in 11 months",
  },
  { label: "360 days", elapsedMs: 31_104_000_000, past: "1 year ago", future: "in 1 year" },
];

describe("formatRelativeTime", () => {
  it.each(boundaryCases)("formats the $label boundary in the past and future", ({ elapsedMs, past, future }) => {
    expect(formatRelativeTime(new Date(NOW_MS - elapsedMs).toISOString(), NOW_MS, "en")).toBe(past);
    expect(formatRelativeTime(new Date(NOW_MS + elapsedMs).toISOString(), NOW_MS, "en")).toBe(future);
  });

  it("keeps an exact timestamp in the past direction at zero", () => {
    expect(formatRelativeTime(new Date(NOW_MS).toISOString(), NOW_MS, "en")).toBe("0 seconds ago");
  });

  it("returns the invalid-date fallback", () => {
    expect(formatRelativeTime("not-a-date", NOW_MS, "en")).toBe("-");
  });
});
