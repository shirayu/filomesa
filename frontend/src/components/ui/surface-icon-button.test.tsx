import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { render } from "@/test/utils/test-utils";
import { SurfaceIconButton } from "./surface-icon-button";

describe("SurfaceIconButton", () => {
  it("renders borderless supporting actions", () => {
    render(<SurfaceIconButton aria-label="Edit" />);

    expect(screen.getByRole("button", { name: "Edit" })).not.toHaveClass("border");
  });
});
