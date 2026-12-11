import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import {
  DashboardPageTemplate,
  DetailPageTemplate,
  ListPageTemplate,
  ReadablePageTemplate,
  SettingsFormPageTemplate,
  TabbedPageTemplate,
} from "./page-templates";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));

const renderTemplate = (ui: React.ReactElement) => render(<MemoryRouter>{ui}</MemoryRouter>);

describe("page templates", () => {
  it("renders dashboard page chrome", () => {
    renderTemplate(
      <DashboardPageTemplate header={{ title: "Dashboard", description: "Overview" }}>
        <div>cards</div>
      </DashboardPageTemplate>,
    );

    expect(screen.getByRole("heading", { name: "Dashboard" })).toBeInTheDocument();
    expect(screen.getByText("Overview")).toBeInTheDocument();
    expect(screen.getByText("cards")).toBeInTheDocument();
    expect(screen.getByText("cards").parentElement).toHaveClass("space-y-6");
  });

  it("centers a header icon when no description is present", () => {
    renderTemplate(<DashboardPageTemplate header={{ title: "Dashboard" }}>cards</DashboardPageTemplate>);

    expect(screen.getByRole("heading", { name: "Dashboard" }).parentElement?.parentElement).toHaveClass("items-center");
  });

  it("renders list page actions", () => {
    renderTemplate(
      <ListPageTemplate header={{ title: "List" }} actions={<button type="button">Create</button>}>
        <div>rows</div>
      </ListPageTemplate>,
    );

    expect(screen.getByRole("button", { name: "Create" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "List" }).closest(".sticky")).toBeInTheDocument();
    expect(screen.getByText("rows")).toBeInTheDocument();
  });

  it("renders settings form dirty actions", () => {
    renderTemplate(
      <SettingsFormPageTemplate
        header={{ title: "Settings" }}
        headerActions={<button type="button">Open maintenance</button>}
        formState={{ isDirty: true, isSaving: false, onSave: () => undefined, onDiscard: () => undefined }}
      >
        <div>fields</div>
      </SettingsFormPageTemplate>,
    );

    expect(screen.getByRole("heading", { name: "Settings (Unsaved)" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Settings (Unsaved)" }).closest(".sticky")).toBeInTheDocument();
    expect(screen.getByText("userSettings.dirty.unsaved")).toHaveClass("bg-destructive");
    expect(screen.getByRole("button", { name: "common.actions.save" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "userSettings.dirty.discard" })).toHaveClass("border");
    expect(screen.getByRole("button", { name: "Open maintenance" })).toBeInTheDocument();
    expect(screen.getByText("fields")).toBeInTheDocument();
  });

  it("renders tabbed page tabs", () => {
    renderTemplate(
      <TabbedPageTemplate
        header={{ title: "Tabbed" }}
        tabsLabel="Sections"
        tabs={[
          { to: "/one", label: "One", active: true },
          { to: "/two", label: "Two", active: false, badge: <span>2</span> },
        ]}
      >
        <div>panel</div>
      </TabbedPageTemplate>,
    );

    expect(screen.getByRole("tablist", { name: "Sections" })).toBeInTheDocument();
    const tabList = screen.getByRole("tablist", { name: "Sections" });
    expect(tabList.closest(".sticky")).toBeInTheDocument();
    expect(tabList).toHaveClass("flex-nowrap", "overflow-x-auto");
    expect(tabList).not.toHaveClass("flex-wrap");
    expect(screen.getByRole("tab", { name: "One" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tab", { name: /Two/ })).toHaveAttribute("href", "/two");
  });

  it("renders bare detail pages without document chrome", () => {
    renderTemplate(
      <DetailPageTemplate header={{ title: "Hidden" }} variant="bare">
        <div>workspace</div>
      </DetailPageTemplate>,
    );

    expect(screen.queryByRole("heading", { name: "Hidden" })).not.toBeInTheDocument();
    expect(screen.getByText("workspace")).toBeInTheDocument();
  });

  it("uses the readable width contract for prose-heavy pages", () => {
    renderTemplate(
      <ReadablePageTemplate header={{ title: "Readable" }}>
        <div>prose</div>
      </ReadablePageTemplate>,
    );

    expect(screen.getByTestId("page-scroll-container").firstElementChild).toHaveClass("max-w-3xl");
  });
});
