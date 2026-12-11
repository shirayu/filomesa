import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { PendingRemotePresentationApplyResult } from "@/features/chat/facade/remotePresentationApply";
import { RemoteChangeIndicator } from "./RemoteChangeIndicator";

const renderIndicator = (onApply: () => Promise<PendingRemotePresentationApplyResult>) =>
  render(<RemoteChangeIndicator onApply={onApply} />);

describe("RemoteChangeIndicator", () => {
  it("explains the paused changes, retained draft, and apply affordance", () => {
    const onApply = vi.fn();
    render(<RemoteChangeIndicator onApply={onApply} />);

    const indicator = screen.getByTestId("remote-change-indicator");
    expect(indicator).toBeInTheDocument();
    expect(indicator).toHaveAttribute("role", "status");
    expect(indicator).toHaveTextContent("New chat update available");
    expect(indicator).toHaveTextContent(
      "Changes to this chat are paused. Your draft and any retained partial response stay until you show the update, which replaces the current chat view.",
    );
    expect(screen.getByRole("button", { name: "Show update" })).toBeInTheDocument();
  });

  it("shows applying state and ignores a second activation until the callback resolves", async () => {
    let resolveApply: (result: PendingRemotePresentationApplyResult) => void = () => undefined;
    const onApply = vi.fn(
      () =>
        new Promise<PendingRemotePresentationApplyResult>((resolve) => {
          resolveApply = resolve;
        }),
    );
    renderIndicator(onApply);

    const button = screen.getByRole("button", { name: "Show update" });
    fireEvent.click(button);
    fireEvent.click(button);

    expect(onApply).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("button", { name: "Applying chat update" })).toBeDisabled();
    expect(screen.getByTestId("remote-change-indicator")).toHaveTextContent("Applying chat update");

    resolveApply({ status: "stale" });
    await waitFor(() => expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument());
  });

  it.each([
    ["applied", "Chat update applied"],
    ["title-only-applied", "Chat update applied"],
  ] as const)("shows success for %s", async (status, expectedMessage) => {
    const onApply = vi.fn().mockResolvedValue({ status });
    renderIndicator(onApply);

    fireEvent.click(screen.getByRole("button", { name: "Show update" }));

    await waitFor(() => expect(screen.getByTestId("remote-change-indicator")).toHaveTextContent(expectedMessage));
    expect(screen.queryByRole("button", { name: "Try again" })).not.toBeInTheDocument();
  });

  it("keeps the same affordance after a stale result and retries the lifecycle callback", async () => {
    const onApply = vi
      .fn()
      .mockResolvedValueOnce({ status: "stale" } satisfies PendingRemotePresentationApplyResult)
      .mockResolvedValueOnce({ status: "applied" } satisfies PendingRemotePresentationApplyResult);
    renderIndicator(onApply);

    fireEvent.click(screen.getByRole("button", { name: "Show update" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));

    await waitFor(() => expect(screen.getByTestId("remote-change-indicator")).toHaveTextContent("Chat update applied"));
    expect(onApply).toHaveBeenCalledTimes(2);
  });

  it.each([
    ["in-flight-stream", "A response is still generating."],
    ["message-edit-draft", "Finish or discard the inline message edit before showing the update."],
    ["unknown-reason", "This chat is busy. Try again when it is ready."],
  ] as const)("shows a retryable safety message for %s", async (reason, expectedMessage) => {
    const unsafeReasonKind = reason === "unknown-reason" ? "unknown-reason" : reason;
    const onApply = vi
      .fn()
      .mockResolvedValue(
        reason === "unknown-reason"
          ? JSON.parse('{"status":"unsafe","unsafeReasonKind":"unknown-reason"}')
          : { status: "unsafe", unsafeReasonKind },
      );
    renderIndicator(onApply);

    fireEvent.click(screen.getByRole("button", { name: "Show update" }));

    await waitFor(() => {
      expect(screen.getByTestId("remote-change-indicator")).toHaveTextContent("Chat update is waiting");
      expect(screen.getByTestId("remote-change-indicator")).toHaveTextContent(expectedMessage);
    });
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
    expect(screen.getByTestId("remote-change-indicator")).not.toHaveTextContent("unknown-reason");
  });

  it("shows a retryable load failure without exposing exception details", async () => {
    const onApply = vi.fn().mockRejectedValue(new Error("internal history detail"));
    renderIndicator(onApply);

    fireEvent.click(screen.getByRole("button", { name: "Show update" }));

    await waitFor(() => {
      expect(screen.getByTestId("remote-change-indicator")).toHaveTextContent("Couldn't load chat update");
      expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
    });
    expect(screen.getByTestId("remote-change-indicator")).not.toHaveTextContent("internal history detail");
  });
});
