import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ROUTES } from "@/constants/routes.gen";
import { AdminMediaRootPage } from "./root";

vi.mock("react-router", async () => {
  const actual = await vi.importActual<typeof import("react-router")>("react-router");
  return {
    ...actual,
    Navigate: ({ to, replace }: { to: string; replace?: boolean }) => (
      <div data-testid="navigate" data-to={to} data-replace={replace ? "true" : "false"} />
    ),
  };
});

describe("AdminMediaRootPage", () => {
  it("redirects to the orphans tab", () => {
    render(<AdminMediaRootPage />);

    const redirect = screen.getByTestId("navigate");
    expect(redirect).toHaveAttribute("data-to", ROUTES.ADMIN_MEDIA_ORPHANS);
    expect(redirect).toHaveAttribute("data-replace", "true");
  });
});
