import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import type { RecoveryProjectionOutcome } from "./runtimeReconciliationFacade";
import {
  finishSessionMutationRecoveryProjection,
  resetRuntimeReconciliationFacadeForTests,
  startSessionMutationRecoveryProjection,
} from "./runtimeReconciliationFacade";
import { useSessionMutationRecoveryStatus } from "./useSessionMutationRecoveryStatus";

const firstSession = buildSessionId("recovery-hook-first");
const secondSession = buildSessionId("recovery-hook-second");
const terminalOutcome = {
  kind: "terminal",
  outcome: { kind: "terminal-handoff", handoff: { kind: "auth-required" } },
} satisfies RecoveryProjectionOutcome;

const Probe = ({ sessionId }: { sessionId?: typeof firstSession }) => {
  const snapshot = useSessionMutationRecoveryStatus(sessionId);
  return <output data-testid="recovery-probe">{snapshot?.sessionId ?? "empty"}</output>;
};

afterEach(() => resetRuntimeReconciliationFacadeForTests());

describe("useSessionMutationRecoveryStatus", () => {
  it("reads gate-close recovery, terminal clearing, session changes, and late-result retention", async () => {
    const { rerender } = render(<Probe sessionId={firstSession} />);
    expect(screen.getByTestId("recovery-probe")).toHaveTextContent("empty");

    startSessionMutationRecoveryProjection(firstSession, "event");
    await waitFor(() => expect(screen.getByTestId("recovery-probe")).toHaveTextContent(firstSession));

    rerender(<Probe sessionId={secondSession} />);
    expect(screen.getByTestId("recovery-probe")).toHaveTextContent("empty");

    startSessionMutationRecoveryProjection(firstSession, "event");
    expect(screen.getByTestId("recovery-probe")).toHaveTextContent("empty");
    startSessionMutationRecoveryProjection(secondSession, "event");
    await waitFor(() => expect(screen.getByTestId("recovery-probe")).toHaveTextContent(secondSession));

    finishSessionMutationRecoveryProjection(secondSession, terminalOutcome);
    await waitFor(() => expect(screen.getByTestId("recovery-probe")).toHaveTextContent("empty"));
  });
});
