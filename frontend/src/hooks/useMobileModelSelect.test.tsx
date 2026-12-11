import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { MobileModelSelectProvider, useMobileModelSelect } from "./useMobileModelSelect";

function MobileModelSelectHarness() {
  const { registerToggle, toggleModelSelect } = useMobileModelSelect();
  const [isVisible, setIsVisible] = useState(false);

  return (
    <>
      <button type="button" onClick={toggleModelSelect}>
        Toggle model selector
      </button>
      <button type="button" onClick={() => registerToggle(() => setIsVisible((visible) => !visible))}>
        Register model selector
      </button>
      {isVisible ? <div>Model selector</div> : null}
    </>
  );
}

describe("MobileModelSelectProvider", () => {
  it("replays a mobile selector toggle requested before the route page registers it", () => {
    render(
      <MobileModelSelectProvider>
        <MobileModelSelectHarness />
      </MobileModelSelectProvider>,
    );

    fireEvent.click(screen.getByRole("button", { name: "Toggle model selector" }));
    expect(screen.queryByText("Model selector")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Register model selector" }));
    expect(screen.getByText("Model selector")).toBeInTheDocument();
  });

  it("cancels queued visibility when toggled twice before registration", () => {
    render(
      <MobileModelSelectProvider>
        <MobileModelSelectHarness />
      </MobileModelSelectProvider>,
    );

    const toggle = screen.getByRole("button", { name: "Toggle model selector" });
    fireEvent.click(toggle);
    fireEvent.click(toggle);
    fireEvent.click(screen.getByRole("button", { name: "Register model selector" }));

    expect(screen.queryByText("Model selector")).not.toBeInTheDocument();
  });
});
