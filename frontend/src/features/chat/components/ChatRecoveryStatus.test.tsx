import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { RecoveryPresentationSnapshot } from "@/features/chat/sessions/runtimeReconciliationFacade";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import { ChatRecoveryStatus } from "./ChatRecoveryStatus";

const snapshotFor = (phase: RecoveryPresentationSnapshot["phase"]): RecoveryPresentationSnapshot => ({
  state: "recovering",
  sessionId: buildSessionId("recovery-status-session"),
  triggerReason: "event",
  phase,
});

describe("ChatRecoveryStatus", () => {
  it("shows the loading message while a recovery is in progress", () => {
    render(<ChatRecoveryStatus snapshot={snapshotFor("in-progress")} />);
    expect(screen.getByText(/Loading the latest canonical chat update\.$/)).toBeTruthy();
  });

  it("does not claim loading while the recovery is stalled", () => {
    const { container } = render(<ChatRecoveryStatus snapshot={snapshotFor("stalled")} />);
    expect(container.textContent).toContain("Review the newer chat update");
    expect(container.textContent).toContain("is paused");
    expect(container.textContent).not.toMatch(/Loading the latest canonical chat update\.$/);
    expect(container.querySelector('[data-recovery-phase="stalled"]')).not.toBeNull();
  });
});
