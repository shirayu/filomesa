import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ComponentProps, ReactNode } from "react";
import { createPortal } from "react-dom";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { ApplicationSidebarSlotsProvider } from "./application-sidebar-slots";
import { Sidebar } from "./Sidebar";

const navigationItems = [{ label: "Chat", icon: () => <span>chat</span>, href: "/chat" }];
const adminItems = [{ label: "Admin", icon: () => <span>admin</span>, href: "/admin" }];

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));

vi.mock("@/hooks/auth/useAuth", () => ({
  useAuth: () => ({ user: { username: "alice", role: "admin" } }),
}));

vi.mock("./navigation", () => ({
  createNavigationItems: () => navigationItems,
  createAdminNavigationItems: () => adminItems,
}));

const navigationRendererMock = vi.fn(({ item }: { item: { label: string } }) => (
  <li data-testid={`nav-${item.label}`}>{item.label}</li>
));

vi.mock("./sidebar/NavigationItem", () => ({
  NavigationItemRenderer: (props: ComponentProps<typeof navigationRendererMock>) => navigationRendererMock(props),
}));

vi.mock("./sidebar/LogoutDialog", () => ({
  LogoutButton: () => <button type="button">logout</button>,
}));

vi.mock("@/features/chat/sessions/ChatSessionList", () => ({
  ChatSessionList: () => <div data-testid="session-list">sessions</div>,
}));

vi.mock("@/features/chat/sessions/ChatSessionQuickActions", () => ({
  ChatSessionQuickActions: () => <div data-testid="session-quick-actions">quick-actions</div>,
}));

describe("Sidebar", () => {
  const renderSidebar = (
    children: ReactNode,
    renderSessionList?: (props: { onOverlayOpenChange?: (overlayId: string, open: boolean) => void }) => ReactNode,
  ) => (
    <ApplicationSidebarSlotsProvider
      value={{
        renderSessionList: renderSessionList ?? (() => <div data-testid="session-list">sessions</div>),
        renderQuickActions: () => <div data-testid="session-quick-actions">quick-actions</div>,
      }}
    >
      {children}
    </ApplicationSidebarSlotsProvider>
  );

  it("renders navigation, sessions, and user info when expanded", async () => {
    const queryClient = new QueryClient();
    render(
      <QueryClientProvider client={queryClient}>
        {renderSidebar(
          <MemoryRouter>
            <Sidebar isPinned={true} onPinnedChange={() => undefined} />
          </MemoryRouter>,
        )}
      </QueryClientProvider>,
    );

    expect(await screen.findByTestId("session-list")).toBeInTheDocument();
    expect(screen.getByTestId("sidebar-session-region")).toContainElement(screen.getByTestId("session-list"));
    expect(screen.getByTestId("sidebar-navigation-region")).not.toContainElement(screen.getByTestId("session-list"));
    expect(screen.getByTestId("session-list").closest("nav")).toBeNull();
    expect(screen.getByText("alice")).toBeInTheDocument();
    expect(navigationRendererMock).toHaveBeenCalledWith(expect.objectContaining({ item: navigationItems[0] }));
    expect(navigationRendererMock).not.toHaveBeenCalledWith(expect.objectContaining({ item: adminItems[0] }));
    const expandedSidebar = within(screen.getByTestId("sidebar-expanded"));
    expect(expandedSidebar.getByRole("link", { name: "Admin" })).toHaveAttribute("href", "/admin");
    expect(expandedSidebar.getByRole("link", { name: "navigation.settings" })).toHaveAttribute("href", "/settings");
  });

  it("uses the shared selected appearance for the Settings footer link on settings routes", () => {
    const queryClient = new QueryClient();
    render(
      <QueryClientProvider client={queryClient}>
        {renderSidebar(
          <MemoryRouter initialEntries={["/settings/display"]}>
            <Sidebar isPinned={true} onPinnedChange={() => undefined} />
          </MemoryRouter>,
        )}
      </QueryClientProvider>,
    );

    const settingsLink = screen.getByRole("link", { name: "navigation.settings" });
    expect(settingsLink).toHaveAttribute("aria-current", "page");
    expect(settingsLink).toHaveClass("bg-primary", "text-primary-foreground");
  });

  it("uses the shared selected appearance for the Admin footer link on nested admin routes", () => {
    const queryClient = new QueryClient();
    render(
      <QueryClientProvider client={queryClient}>
        {renderSidebar(
          <MemoryRouter initialEntries={["/admin/media/active"]}>
            <Sidebar isPinned={true} onPinnedChange={() => undefined} />
          </MemoryRouter>,
        )}
      </QueryClientProvider>,
    );

    const adminLink = screen.getByRole("link", { name: "Admin" });
    expect(adminLink).toHaveAttribute("aria-current", "page");
    expect(adminLink).toHaveClass("bg-primary", "text-primary-foreground");
  });

  it("hides user info and session list when collapsed", async () => {
    const queryClient = new QueryClient();
    render(
      <QueryClientProvider client={queryClient}>
        {renderSidebar(
          <MemoryRouter>
            <Sidebar isPinned={false} onPinnedChange={() => undefined} />
          </MemoryRouter>,
        )}
      </QueryClientProvider>,
    );

    const railSidebar = within(screen.getByTestId("sidebar-rail"));
    expect(railSidebar.queryByTestId("session-list")).not.toBeInTheDocument();
    expect(railSidebar.queryByText("alice")).not.toBeInTheDocument();
  });

  it("opens a peek when hovering the rail trigger, not the whole rail", async () => {
    const user = userEvent.setup();
    const onPinnedChange = vi.fn();
    const queryClient = new QueryClient();

    render(
      <QueryClientProvider client={queryClient}>
        {renderSidebar(
          <MemoryRouter>
            <Sidebar isPinned={false} onPinnedChange={onPinnedChange} />
          </MemoryRouter>,
        )}
      </QueryClientProvider>,
    );

    const sidebar = screen.getByTestId("sidebar");
    const rail = screen.getByTestId("sidebar-rail");
    const railTrigger = within(rail).getByTestId("sidebar-rail-trigger");
    expect(rail).toBeVisible();

    await user.hover(railTrigger);
    expect(sidebar).toHaveAttribute("data-sidebar-state", "peek");
    expect(rail).not.toBeInTheDocument();
    expect(screen.getByTestId("sidebar-expanded")).toBeInTheDocument();
    expect(screen.getByTestId("sidebar-pin")).toBeVisible();
  });

  it("keeps an overlay mounted through pointer leave and closes the peek after the overlay closes", async () => {
    const user = userEvent.setup();
    const queryClient = new QueryClient();
    render(
      <QueryClientProvider client={queryClient}>
        {renderSidebar(
          <MemoryRouter>
            <Sidebar isPinned={false} onPinnedChange={() => undefined} />
          </MemoryRouter>,
          ({ onOverlayOpenChange }) => (
            <>
              <button type="button" onClick={() => onOverlayOpenChange?.("test-overlay", true)}>
                Open overlay
              </button>
              <button type="button" onClick={() => onOverlayOpenChange?.("test-overlay", false)}>
                Close overlay inside sidebar
              </button>
              {createPortal(
                <button
                  type="button"
                  data-testid="outside-overlay"
                  onClick={() => onOverlayOpenChange?.("test-overlay", false)}
                >
                  Close overlay
                </button>,
                document.body,
              )}
            </>
          ),
        )}
      </QueryClientProvider>,
    );

    const sidebar = screen.getByTestId("sidebar");
    await user.hover(screen.getByTestId("sidebar-rail-trigger"));
    await user.click(screen.getByRole("button", { name: "Open overlay" }));
    fireEvent.pointerLeave(sidebar, { relatedTarget: document.body });
    fireEvent.pointerOver(screen.getByTestId("outside-overlay"), { relatedTarget: sidebar });
    expect(sidebar).toHaveAttribute("data-sidebar-state", "peek");

    await user.click(screen.getByRole("button", { name: "Close overlay" }));
    expect(sidebar).toHaveAttribute("data-sidebar-state", "rail");

    await user.hover(screen.getByTestId("sidebar-rail-trigger"));
    await user.click(screen.getByRole("button", { name: "Open overlay" }));
    fireEvent.pointerLeave(sidebar, { relatedTarget: document.body });
    fireEvent.pointerOver(screen.getByRole("button", { name: "Open overlay" }), { relatedTarget: document.body });
    await user.click(screen.getByRole("button", { name: "Close overlay inside sidebar" }));
    expect(sidebar).toHaveAttribute("data-sidebar-state", "peek");
  });

  it("keeps pin and collapse as separate actions", async () => {
    const user = userEvent.setup();
    const onPinnedChange = vi.fn();
    const queryClient = new QueryClient();

    render(
      <QueryClientProvider client={queryClient}>
        {renderSidebar(
          <MemoryRouter>
            <Sidebar isPinned={true} onPinnedChange={onPinnedChange} />
          </MemoryRouter>,
        )}
      </QueryClientProvider>,
    );

    const unpinButton = screen.getByTestId("sidebar-unpin");
    expect(unpinButton).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByTestId("sidebar-pinned-icon")).toHaveAttribute("fill", "currentColor");

    await user.click(unpinButton);
    await user.click(screen.getByTestId("sidebar-collapse"));

    expect(onPinnedChange).toHaveBeenCalledWith(false);
  });
});
