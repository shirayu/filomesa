import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MediaExpirationTimer } from "./media-expiration-timer";

vi.mock("react-i18next", async (importOriginal) => {
  const actual = await importOriginal<typeof import("react-i18next")>();
  return {
    ...actual,
    useTranslation: () => ({ t: (key: string) => key }),
  };
});

describe("MediaExpirationTimer", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-01-01T00:00:00Z"));
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("renders a live countdown with the supplied styling and absolute-time title", () => {
    const expiresAt = "2026-01-01T01:01:01Z";

    render(<MediaExpirationTimer expiresAt={expiresAt} className="text-warning" />);

    const timer = screen.getByText("01:01:01").parentElement;
    expect(timer).toHaveClass("text-warning");
    expect(timer).toHaveAttribute("title", new Date(expiresAt).toLocaleString());

    act(() => {
      vi.advanceTimersByTime(1000);
    });
    expect(screen.getByText("01:01:00")).toBeInTheDocument();
  });

  it("renders the expired label without mounting a countdown for past dates", () => {
    render(<MediaExpirationTimer expiresAt="2025-12-31T23:59:59Z" className="text-muted" />);

    const expired = screen.getByText("media.expiration.expired");
    expect(expired).toHaveClass("text-muted");
    expect(expired).not.toHaveAttribute("title");
    expect(screen.queryByText(/\d{2}:\d{2}:\d{2}/)).not.toBeInTheDocument();
  });
});
