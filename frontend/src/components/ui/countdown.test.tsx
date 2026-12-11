import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Countdown } from "./countdown";

describe("Countdown", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-01-01T00:00:00Z"));
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("renders remaining time and ticks down", () => {
    render(<Countdown expirationTimestamp={Math.floor(Date.now() / 1000) + 3661} />);

    expect(screen.getByText("01:01:01")).toBeInTheDocument();

    act(() => {
      vi.advanceTimersByTime(1000);
    });
    expect(screen.getByText("01:01:00")).toBeInTheDocument();
  });

  it("renders expired for past timestamps", () => {
    render(<Countdown expirationTimestamp={Math.floor(Date.now() / 1000) - 1} />);

    expect(screen.getByText("Expired")).toBeInTheDocument();
  });
});
