import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import i18n from "@/lib/i18n";
import { render } from "@/test/utils/test-utils";
import { AdminDashboardPage } from "./root";

describe("AdminDashboardPage", () => {
  it("shows shortcuts without inline system status or version summaries", () => {
    render(<AdminDashboardPage />);

    expect(screen.getAllByRole("link", { name: "System Information" })).toHaveLength(1);
    expect(screen.getByRole("link", { name: "System Information" })).toHaveAttribute("href", "/admin/system-info");
    expect(screen.queryByRole("link", { name: "System Status" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Version Information" })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Maintenance Settings" })).toHaveAttribute(
      "href",
      "/admin/maintenance-settings",
    );
    expect(screen.getByRole("link", { name: "Chat Streaming Settings" })).toHaveAttribute(
      "href",
      "/admin/chat-streaming-settings",
    );
    expect(screen.getByRole("link", { name: "Server Configuration" })).toHaveAttribute("href", "/admin/info");
    expect(screen.queryByRole("link", { name: "Info" })).not.toBeInTheDocument();
    expect(screen.getByText("Settings")).toBeInTheDocument();
    expect(screen.getByText("Information")).toBeInTheDocument();
    expect(screen.queryByText("Operations")).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "View System Status" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "View Version Information" })).not.toBeInTheDocument();
    expect(screen.queryByText("Healthy")).not.toBeInTheDocument();
  });

  it("has no legacy status or version shortcut locale keys", () => {
    expect(i18n.exists("admin.dashboard.shortcuts.items.systemStatus")).toBe(false);
    expect(i18n.exists("admin.dashboard.shortcuts.items.version")).toBe(false);
    expect(i18n.exists("admin.dashboard.shortcuts.operations.title")).toBe(false);
    expect(i18n.exists("settings.sections.info")).toBe(false);
  });
});
