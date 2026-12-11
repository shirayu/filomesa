import { screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { render } from "@/test/utils/test-utils";
import { RelativeTimestamp } from "./RelativeTimestamp";

describe("RelativeTimestamp", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-07-11T00:00:00Z"));
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("renders a relative timestamp with an absolute-time override", () => {
    render(
      <RelativeTimestamp
        value="2026-07-10T23:00:00Z"
        emptyLabel="Unavailable"
        formatTime={(value) => `formatted:${value}`}
      />,
    );

    expect(screen.getByText("formatted:2026-07-10T23:00:00Z (1 hour ago)")).toBeInTheDocument();
  });

  it("renders future timestamps with the same relative formatter", () => {
    render(<RelativeTimestamp value="2026-07-11T00:01:00Z" emptyLabel="Unavailable" />);

    expect(screen.getByText(/\(in 1 minute\)/)).toBeInTheDocument();
  });

  it("preserves empty and invalid timestamp fallbacks", () => {
    const { rerender } = render(<RelativeTimestamp value={null} emptyLabel="Unavailable" />);
    expect(screen.getByText("Unavailable")).toBeInTheDocument();

    rerender(<RelativeTimestamp value="not-a-date" emptyLabel="Unavailable" />);
    expect(screen.getByText("not-a-date (-)")).toBeInTheDocument();
  });
});
