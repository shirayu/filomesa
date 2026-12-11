import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { ContextUsageDisplay } from "@/features/chat/components/contextUsage";
import { ContextUsageIndicator } from "./ContextUsageIndicator";

describe("ContextUsageIndicator", () => {
  it("renders known usage with min/max/value and an accessible progress name", () => {
    const usage: ContextUsageDisplay = {
      status: "known",
      usedTokens: 4000,
      windowTokens: 8000,
      percentage: 50,
      sourceKey: "provider_reported",
    };
    render(<ContextUsageIndicator usage={usage} />);

    const indicator = screen.getByTestId("context-usage-indicator");
    expect(indicator).toHaveTextContent("4,000 / 8,000 (50.0%)");

    const progressbar = screen.getByRole("progressbar");
    expect(progressbar).toHaveAttribute("aria-valuemin", "0");
    expect(progressbar).toHaveAttribute("aria-valuemax", "100");
    expect(progressbar).toHaveAttribute("aria-valuenow", "50");
    expect(progressbar.getAttribute("aria-label")).toContain("4,000");
    expect(progressbar.getAttribute("aria-label")).toContain("8,000");
    expect(progressbar.getAttribute("aria-label")).toContain("provider-reported");
  });

  it("does not clamp the displayed text at 100% but clamps the visual bar width", () => {
    const usage: ContextUsageDisplay = {
      status: "known",
      usedTokens: 12345,
      windowTokens: 8000,
      percentage: 154.3,
      sourceKey: "configured",
    };
    render(<ContextUsageIndicator usage={usage} />);

    expect(screen.getByTestId("context-usage-indicator")).toHaveTextContent("12,345 / 8,000 (154.3%)");
    const progressbar = screen.getByRole("progressbar");
    expect(progressbar).toHaveAttribute("aria-valuenow", "100");
    expect(screen.getByTestId("context-usage-indicator-bar").style.width).toBe("100%");
  });

  it("renders known-streaming with a xxx+ / yyy (percentage%) lower bound and an animated unfilled track", () => {
    const usage: ContextUsageDisplay = {
      status: "known-streaming",
      usedTokens: 4000,
      windowTokens: 8000,
      percentage: 50,
      sourceKey: "provider_reported",
    };
    render(<ContextUsageIndicator usage={usage} />);

    const indicator = screen.getByTestId("context-usage-indicator");
    expect(indicator).toHaveTextContent("4,000+ / 8,000 (50.0%+)");

    const progressbar = screen.getByRole("progressbar");
    expect(progressbar).toHaveAttribute("aria-valuenow", "50");
    expect(progressbar.getAttribute("aria-label")).toContain("at least");
    expect(progressbar.className).toContain("animate-measuring-stripes");

    const bar = screen.getByTestId("context-usage-indicator-bar");
    expect(bar.style.backgroundColor).not.toBe("");
    expect(bar.className).not.toContain("animate-measuring-stripes");
  });

  it("reserves the same used-number slot width in known-streaming as in known, so the turn completing does not shift the layout", () => {
    const streaming: ContextUsageDisplay = {
      status: "known-streaming",
      usedTokens: 4000,
      windowTokens: 8000,
      percentage: 50,
      sourceKey: "provider_reported",
    };
    const { container: streamingContainer } = render(<ContextUsageIndicator usage={streaming} />);
    const streamingNumberSlot = streamingContainer.querySelector<HTMLElement>(
      '[data-testid="context-usage-indicator"] span span',
    );

    const known: ContextUsageDisplay = {
      status: "known",
      usedTokens: 4321,
      windowTokens: 8000,
      percentage: 54.0,
      sourceKey: "provider_reported",
    };
    const { container: knownContainer } = render(<ContextUsageIndicator usage={known} />);
    const knownNumberSlot = knownContainer.querySelector<HTMLElement>(
      '[data-testid="context-usage-indicator"] span span',
    );

    expect(streamingNumberSlot).not.toBeNull();
    expect(knownNumberSlot).not.toBeNull();
    expect(streamingNumberSlot?.style.minWidth).toBe(knownNumberSlot?.style.minWidth);
  });

  it("renders window-only with the window token count, a ? usage placeholder, and a gray unfilled-progress bar, no fake 0%", () => {
    const usage: ContextUsageDisplay = {
      status: "window-only",
      windowTokens: 8000,
      sourceKey: "provider_reported",
      reasonKey: "usageUnavailable",
    };
    render(<ContextUsageIndicator usage={usage} />);

    const indicator = screen.getByTestId("context-usage-indicator");
    expect(indicator).toHaveTextContent("8,000");
    expect(indicator).toHaveTextContent("?");

    const progressbar = screen.getByRole("progressbar");
    expect(progressbar).toHaveAttribute("aria-valuenow", "0");
    expect(progressbar.getAttribute("aria-label")).not.toContain("undefined");
    expect(progressbar.getAttribute("aria-label")).toContain("unavailable");
    expect(progressbar.getAttribute("aria-label")).toContain("provider-reported");
    const bar = screen.getByTestId("context-usage-indicator-bar");
    expect(bar.style.backgroundColor).toBe("");
    expect(bar.style.width).toBe("100%");
  });

  it("renders input-limit-only using the LiteLLM catalog source label", () => {
    const usage: ContextUsageDisplay = {
      status: "input-limit-only",
      usedTokens: 3000,
      limitTokens: 6000,
      percentage: 50,
      sourceKey: "litellm_catalog",
    };
    render(<ContextUsageIndicator usage={usage} />);

    expect(screen.getByTestId("context-usage-indicator")).toHaveTextContent("3,000 / 6,000 input limit (50.0%)");
    const progressbar = screen.getByRole("progressbar");
    expect(progressbar.getAttribute("aria-label")).toContain("LiteLLM catalog");
  });

  it("renders unknown with a ? placeholder, a gray unfilled-progress bar, and no fake percentage", () => {
    const usage: ContextUsageDisplay = { status: "unknown", reasonKey: "windowUnknown" };
    render(<ContextUsageIndicator usage={usage} />);

    const indicator = screen.getByTestId("context-usage-indicator");
    expect(indicator).toHaveTextContent("?");

    const progressbar = screen.getByRole("progressbar");
    expect(progressbar).toHaveAttribute("aria-valuenow", "0");
    expect(progressbar.getAttribute("aria-label")).toContain("unavailable");
    const bar = screen.getByTestId("context-usage-indicator-bar");
    expect(bar.style.backgroundColor).toBe("");
    expect(bar.style.width).toBe("100%");
  });

  it("shows the same explanation as a tooltip on hover for a known state", async () => {
    const user = userEvent.setup();
    const usage: ContextUsageDisplay = {
      status: "known",
      usedTokens: 4000,
      windowTokens: 8000,
      percentage: 50,
      sourceKey: "provider_reported",
    };
    render(<ContextUsageIndicator usage={usage} />);

    await user.hover(screen.getByTestId("context-usage-indicator"));

    const tooltip = await screen.findByRole("tooltip");
    expect(tooltip).toHaveTextContent("provider-reported");
  });

  it("shows a hover tooltip explaining why usage is unknown, matching the ? state", async () => {
    const user = userEvent.setup();
    const usage: ContextUsageDisplay = { status: "unknown", reasonKey: "windowUnknown" };
    render(<ContextUsageIndicator usage={usage} />);

    await user.hover(screen.getByTestId("context-usage-indicator"));

    const tooltip = await screen.findByRole("tooltip");
    expect(tooltip).toHaveTextContent("unavailable");
  });
});
