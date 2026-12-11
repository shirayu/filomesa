import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import "@/lib/i18n";
import { SettingsPage } from "./root";

describe("SettingsPage", () => {
  it("links to public license information from the related pages section", () => {
    render(
      <MemoryRouter initialEntries={["/settings"]}>
        <SettingsPage />
      </MemoryRouter>,
    );

    expect(screen.getByRole("link", { name: "Licenses" })).toHaveAttribute("href", "/licenses");
  });
});
