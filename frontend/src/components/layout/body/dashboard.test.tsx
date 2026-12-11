import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { ROUTES } from "@/constants/routes.gen";
import { DashboardShortcutCard } from "./dashboard";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));

describe("DashboardShortcutCard", () => {
  it("keeps the navigation cue visible for compact touch surfaces", () => {
    render(
      <MemoryRouter>
        <DashboardShortcutCard to={ROUTES.ADMIN_MEDIA_ROOT} title="Media" variant="compact" />
      </MemoryRouter>,
    );

    const link = screen.getByRole("link", { name: /Media/ });
    expect(link).toHaveAttribute("href", ROUTES.ADMIN_MEDIA_ROOT);
    expect(link.querySelectorAll("svg")[1]).toHaveClass("opacity-100");
  });
});
