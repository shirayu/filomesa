import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "./tooltip";

const OpenTooltip = ({ children }: { children: React.ReactNode }) => (
  <TooltipProvider>
    <Tooltip open>
      <TooltipTrigger>trigger</TooltipTrigger>
      <TooltipContent>{children}</TooltipContent>
    </Tooltip>
  </TooltipProvider>
);

describe("TooltipContent", () => {
  it("renders tooltip content when open", () => {
    render(
      <OpenTooltip>
        <span>tooltip text</span>
      </OpenTooltip>,
    );
    // Radix duplicates content into a hidden aria span; at least one instance must be in the document
    expect(screen.getAllByText("tooltip text").length).toBeGreaterThan(0);
  });

  it("renders tooltip content outside the trigger container via Portal", () => {
    const { container } = render(
      <OpenTooltip>
        <span>portal content</span>
      </OpenTooltip>,
    );

    // Radix duplicates content into a visible span and a hidden aria span — both are outside container
    const [visibleContent] = screen.getAllByText("portal content");
    expect(visibleContent).toBeInTheDocument();

    // Portal mounts outside the render container, directly under document.body
    expect(container.contains(visibleContent)).toBe(false);
    expect(document.body.contains(visibleContent)).toBe(true);
  });
});
