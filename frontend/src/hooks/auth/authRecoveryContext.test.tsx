import { act, render, screen } from "@testing-library/react";
import { StrictMode, useSyncExternalStore } from "react";
import { describe, expect, it, vi } from "vitest";
import { AuthRecoveryProvider, useAuthRecoveryService } from "@/hooks/auth/authRecoveryContext";
import { createAuthRecoveryService } from "@/hooks/auth/authRecoveryService";

const RecoveryProbe = ({ label }: { label: string }) => {
  const service = useAuthRecoveryService();
  const snapshot = useSyncExternalStore(service.subscribeAuthRequiredMarker, service.getAuthRequiredSnapshot);

  return (
    <button type="button" onClick={() => service.requireAuth(new Error(`${label} expired`))}>
      {label}: {snapshot === null ? "clear" : "required"}
    </button>
  );
};

describe("AuthRecoveryProvider", () => {
  it("keeps recovery state isolated between injected service instances", () => {
    const serviceA = createAuthRecoveryService();
    const serviceB = createAuthRecoveryService();

    render(
      <StrictMode>
        <AuthRecoveryProvider service={serviceA}>
          <RecoveryProbe label="tree A" />
        </AuthRecoveryProvider>
      </StrictMode>,
    );
    render(
      <StrictMode>
        <AuthRecoveryProvider service={serviceB}>
          <RecoveryProbe label="tree B" />
        </AuthRecoveryProvider>
      </StrictMode>,
    );

    expect(screen.getByRole("button", { name: "tree A: clear" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "tree B: clear" })).toBeInTheDocument();

    act(() => {
      screen.getByRole("button", { name: "tree A: clear" }).click();
    });

    expect(screen.getByRole("button", { name: "tree A: required" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "tree B: clear" })).toBeInTheDocument();

    act(() => {
      screen.getByRole("button", { name: "tree B: clear" }).click();
    });

    expect(screen.getByRole("button", { name: "tree B: required" })).toBeInTheDocument();
  });

  it("cleans up marker listeners across StrictMode mount and unmount", () => {
    const service = createAuthRecoveryService();
    const originalSubscribe = service.subscribeAuthRequiredMarker;
    const unsubscribe = vi.fn();
    vi.spyOn(service, "subscribeAuthRequiredMarker").mockImplementation((listener) => {
      const cleanup = originalSubscribe(listener);
      return () => {
        unsubscribe();
        cleanup();
      };
    });

    const tree = render(
      <StrictMode>
        <AuthRecoveryProvider service={service}>
          <RecoveryProbe label="tree" />
        </AuthRecoveryProvider>
      </StrictMode>,
    );

    tree.unmount();

    expect(unsubscribe).toHaveBeenCalled();
    expect(() => service.requireAuth(new Error("after unmount"))).not.toThrow();
  });
});
