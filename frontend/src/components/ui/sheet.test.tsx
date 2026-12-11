import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Sheet, SheetContent } from "@/components/ui/sheet";

describe("SheetContent", () => {
  it.each(["left", "right"] as const)("keeps the %s sheet inside independent safe-area insets", (side) => {
    render(
      <Sheet open>
        <SheetContent side={side}>Sheet body</SheetContent>
      </Sheet>,
    );

    const content = screen.getByRole("dialog");
    expect(content).toHaveClass("top-[var(--safe-area-inset-top)]", "bottom-[var(--safe-area-inset-bottom)]");
  });

  it("keeps the close control reachable on coarse pointers", () => {
    render(
      <Sheet open>
        <SheetContent>Sheet body</SheetContent>
      </Sheet>,
    );

    expect(screen.getByRole("button", { name: "Close" })).toHaveClass("touch-target", "inline-flex", "size-8");
  });
});
