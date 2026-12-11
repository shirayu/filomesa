import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { MobileParametersProvider, type MobileParametersTab, useMobileParameters } from "./useMobileParameters";

function MobileParametersHarness() {
  const { registerToggle, openParameters } = useMobileParameters();
  const [activeTab, setActiveTab] = useState<MobileParametersTab | null>(null);

  return (
    <>
      <button type="button" onClick={() => openParameters("workflows")}>
        Open workflows
      </button>
      <button type="button" onClick={() => openParameters("execution")}>
        Open execution
      </button>
      <button type="button" onClick={() => registerToggle((tab) => setActiveTab(tab ?? "workflows"))}>
        Register parameters panel
      </button>
      {activeTab ? <div>Active tab: {activeTab}</div> : null}
    </>
  );
}

describe("MobileParametersProvider", () => {
  it("opens the requested panel after its route page registers", () => {
    render(
      <MobileParametersProvider>
        <MobileParametersHarness />
      </MobileParametersProvider>,
    );

    fireEvent.click(screen.getByRole("button", { name: "Open workflows" }));
    expect(screen.queryByText("Active tab: workflows")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Register parameters panel" }));
    expect(screen.getByText("Active tab: workflows")).toBeInTheDocument();
  });

  it("replays the most recent panel request made before registration", () => {
    render(
      <MobileParametersProvider>
        <MobileParametersHarness />
      </MobileParametersProvider>,
    );

    fireEvent.click(screen.getByRole("button", { name: "Open workflows" }));
    fireEvent.click(screen.getByRole("button", { name: "Open execution" }));
    fireEvent.click(screen.getByRole("button", { name: "Register parameters panel" }));

    expect(screen.getByText("Active tab: execution")).toBeInTheDocument();
  });
});
