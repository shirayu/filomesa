import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { CrossTabGenerationHintBadge } from "./CrossTabGenerationHintBadge";

describe("CrossTabGenerationHintBadge", () => {
  it("renders the auxiliary remote-generation hint as a polite status region", () => {
    render(<CrossTabGenerationHintBadge />);

    const hint = screen.getByTestId("cross-tab-generation-hint");
    expect(hint).toBeInTheDocument();
    expect(hint).toHaveAttribute("role", "status");
    expect(hint).toHaveTextContent("Generating in another tab");
  });
});
