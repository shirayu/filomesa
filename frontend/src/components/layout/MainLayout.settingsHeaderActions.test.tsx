import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { renderMainLayout, setMatchMedia } from "./MainLayout.testUtils";
import { SettingsFormPageTemplate } from "./page-templates";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

const SETTINGS_PAGE_TITLE = "userSettings.dashboard.cards./settings/display.title";

const TestIcon = ({ className }: { className?: string }) => (
  <svg data-testid="settings-page-icon" className={className} aria-hidden="true" />
);

const SettingsFormPage = () => {
  const [isDirty, setIsDirty] = useState(true);
  return (
    <SettingsFormPageTemplate
      header={{ title: SETTINGS_PAGE_TITLE, icon: TestIcon, iconClassName: "text-primary" }}
      formState={{
        isDirty,
        isSaving: false,
        hasErrors: false,
        onSave: () => setIsDirty(false),
        onDiscard: () => setIsDirty(false),
      }}
    >
      <div>fields</div>
    </SettingsFormPageTemplate>
  );
};

describe("MainLayout settings header actions", () => {
  it("shows the page title only once on mobile widths", () => {
    setMatchMedia(false);
    renderMainLayout({
      initialEntries: ["/settings/display"],
      children: <SettingsFormPage />,
    });

    expect(screen.getAllByText(SETTINGS_PAGE_TITLE)).toHaveLength(1);
  });

  it("keeps both the mobile header title and the page heading on desktop widths", () => {
    setMatchMedia(true);
    renderMainLayout({
      initialEntries: ["/settings/display"],
      children: <SettingsFormPage />,
    });

    expect(screen.getByRole("heading", { name: `${SETTINGS_PAGE_TITLE} (Unsaved)` })).toBeInTheDocument();
  });

  it("renders Discard/Save inside the mobile header instead of a dedicated row", () => {
    setMatchMedia(false);
    renderMainLayout({
      initialEntries: ["/settings/display"],
      children: <SettingsFormPage />,
    });

    const header = screen.getByTestId("global-mobile-header");
    expect(
      screen.getByRole("button", { name: "common.actions.save" }).closest('[data-testid="global-mobile-header"]'),
    ).toBe(header);
    expect(screen.getByRole("button", { name: "userSettings.dirty.discard" })).toBeInTheDocument();
    expect(screen.getByText("userSettings.dirty.unsaved").closest('[data-testid="global-mobile-header"]')).toBe(header);
    expect(screen.getByRole("button", { name: "userSettings.dirty.discard" })).toHaveClass("size-9");
    expect(screen.getByRole("button", { name: "common.actions.save" })).toHaveClass("size-9");
  });

  it("does not discard directly from the mobile header without confirming the unsaved dialog", async () => {
    const user = userEvent.setup();
    setMatchMedia(false);
    renderMainLayout({
      initialEntries: ["/settings/display"],
      children: <SettingsFormPage />,
    });

    await user.click(screen.getByRole("button", { name: "userSettings.dirty.discard" }));

    expect(screen.getByText("userSettings.dirty.title")).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "userSettings.dirty.discard" }).length).toBeGreaterThanOrEqual(1);

    expect(screen.getByRole("button", { name: "userSettings.dirty.keepEditing" })).toBeInTheDocument();
  });

  it("moves the header icon into the mobile header instead of leaving it stranded", () => {
    setMatchMedia(false);
    renderMainLayout({
      initialEntries: ["/settings/display"],
      children: <SettingsFormPage />,
    });

    const header = screen.getByTestId("global-mobile-header");
    const icons = screen.getAllByTestId("settings-page-icon");
    expect(icons).toHaveLength(1);
    expect(header.contains(icons[0])).toBe(true);
  });

  it("keeps the header icon in the page heading on desktop widths", () => {
    setMatchMedia(true);
    renderMainLayout({
      initialEntries: ["/settings/display"],
      children: <SettingsFormPage />,
    });

    const header = screen.queryByTestId("global-mobile-header");
    const icons = screen.getAllByTestId("settings-page-icon");
    expect(icons).toHaveLength(1);
    expect(header).not.toBeInTheDocument();
  });

  it("does not render the settings header actions provider outside a settings form page", () => {
    setMatchMedia(false);
    renderMainLayout({ initialEntries: ["/chat"] });

    expect(screen.queryByRole("button", { name: "common.actions.save" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "userSettings.dirty.discard" })).not.toBeInTheDocument();
  });
});
