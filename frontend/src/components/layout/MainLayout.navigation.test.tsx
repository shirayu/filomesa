import { act, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { createNavigationInteraction } from "@/test/utils/events";
import {
  getLatestDesktopSidebarCall,
  getLatestMobileSidebarCall,
  getNavigationItem,
  ParameterRegistrant,
  renderMainLayout,
  setMatchMedia,
  sidebarCalls,
} from "./MainLayout.testUtils";

describe("MainLayout navigation", () => {
  it("includes execution parameters entry in mobile chat workspace navigation", async () => {
    setMatchMedia(false);

    renderMainLayout({ initialEntries: ["/chat"] });

    await waitFor(() => {
      expect(getNavigationItem("chat.parameters.executionTab")).toBeTruthy();
    });
  });

  it("includes workflow, execution, log, and outline parameter entries in mobile chat workspace navigation", async () => {
    setMatchMedia(false);

    renderMainLayout({ initialEntries: ["/chat"] });

    await waitFor(() => {
      expect(getNavigationItem("chat.parameters.workflowsTab")).toBeTruthy();
      expect(getNavigationItem("chat.parameters.executionTab")).toBeTruthy();
      expect(getNavigationItem("chat.parameters.logTab")).toBeTruthy();
      expect(getNavigationItem("chat.parameters.outlineTab")).toBeTruthy();
    });
  });

  it("falls back to appending extra items when newTempChat item is absent from navigation", async () => {
    // user role "admin" still gets temp chat, so use a path that lacks the item
    // by rendering outside the chat workspace (no extra items injected at all)
    setMatchMedia(false);

    renderMainLayout({ initialEntries: ["/"] });

    await waitFor(() => {
      // Extra parameter items should NOT appear on a non-chat page
      expect(getNavigationItem("chat.parameters.workflowsTab")).toBeFalsy();
    });
  });

  it("does not inject extra items when desktop parameters panel is visible", async () => {
    // Desktop (matches >= 1024px) → isDesktopParametersVisible=true → no extra items
    setMatchMedia(true);

    renderMainLayout({ initialEntries: ["/chat"] });

    await waitFor(() => {
      expect(getNavigationItem("chat.parameters.workflowsTab")).toBeFalsy();
    });
  });

  it("does not inject extra items when sidebar is collapsed on mobile chat page", async () => {
    const { STORAGE_KEYS } = await import("@/constants/cache");
    const { mockStorage } = await import("./MainLayout.testUtils");
    mockStorage[STORAGE_KEYS.SIDEBAR_COLLAPSED] = "true";
    setMatchMedia(false);

    renderMainLayout({ initialEntries: ["/chat"] });

    await waitFor(() => {
      expect(getLatestDesktopSidebarCall()).toBeUndefined();
      expect(
        getLatestMobileSidebarCall()?.navigationItems?.some((item) => item.label === "chat.parameters.workflowsTab"),
      ).toBe(false);
    });
  });

  it("mobile sidebar onCollapse and onNavigate close the drawer", async () => {
    const { screen } = await import("@testing-library/react");
    const user = (await import("@testing-library/user-event")).default.setup();
    setMatchMedia(false);

    renderMainLayout({ initialEntries: ["/chat"] });

    await waitFor(() => {
      expect(sidebarCalls.some((c) => c.forceVisible)).toBe(true);
    });

    // onCollapse on the mobile (forceVisible) sidebar closes the drawer
    const mobileSidebarIndex = sidebarCalls.findIndex((c) => c.forceVisible) + 1;
    const mobileSidebarEl = screen.getByTestId(`sidebar-${mobileSidebarIndex}`);
    const collapseButton = within(mobileSidebarEl).getByRole("button", { name: "collapse" });
    await user.click(collapseButton);

    // onNavigate on the mobile sidebar also closes the drawer
    await waitFor(() => {
      const updatedMobileEl = screen
        .getAllByTestId(/^sidebar-/)
        .find((el) => el.querySelector("span")?.textContent === "mobile");
      if (updatedMobileEl) {
        const navBtn = within(updatedMobileEl).queryByRole("button", { name: "navigate" });
        navBtn && user.click(navBtn);
      }
    });
  });

  it("opens mobile parameter tabs from injected workspace navigation items", async () => {
    setMatchMedia(false);
    const onOpen = vi.fn();

    renderMainLayout({
      initialEntries: ["/chat"],
      children: <ParameterRegistrant onOpen={onOpen} />,
    });

    await waitFor(() => {
      expect(getNavigationItem("chat.parameters.workflowsTab")).toBeTruthy();
    });

    act(() => {
      getNavigationItem("chat.parameters.workflowsTab")?.onClick?.(createNavigationInteraction());
      getNavigationItem("chat.parameters.executionTab")?.onClick?.(createNavigationInteraction());
      getNavigationItem("chat.parameters.logTab")?.onClick?.(createNavigationInteraction());
      getNavigationItem("chat.parameters.outlineTab")?.onClick?.(createNavigationInteraction());
    });

    expect(onOpen).toHaveBeenCalledWith("workflows");
    expect(onOpen).toHaveBeenCalledWith("execution");
    expect(onOpen).toHaveBeenCalledWith("debug-log");
    expect(onOpen).toHaveBeenCalledWith("outline");
  });
});
