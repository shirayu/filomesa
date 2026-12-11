import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

const authState = vi.hoisted(() => ({ isAuthenticated: false, isLoading: false }));

vi.mock("@/hooks/auth/useAuth", () => ({ useAuth: () => authState }));

// Mirrors the real contract: the hook throws outside the provider, the provider is only mounted
// by authenticated routes (or by the public shell for a signed-in visitor).
vi.mock("@/hooks/useUserSetting", async () => {
  const { createContext, useContext } = await import("react");
  const Context = createContext<boolean>(false);
  return {
    UserSettingProvider: ({ children }: { children: React.ReactNode }) => (
      <Context.Provider value={true}>{children}</Context.Provider>
    ),
    useUserSetting: () => {
      if (!useContext(Context)) throw new Error("useUserSetting must be used within UserSettingProvider");
      return {};
    },
  };
});

// The real MainLayout needs app-level providers unrelated to this contract. This stand-in keeps
// its relevant behavior: it applies the route composition and renders the sidebar slots.
vi.mock("@/components/layout/MainLayout", async () => {
  const { useApplicationSidebarSlots } = await import("@/components/layout/application-sidebar-slots");
  const Sidebar = ({ children }: { children: React.ReactNode }) => {
    const slots = useApplicationSidebarSlots();
    return (
      <div>
        {slots.renderQuickActions?.({ collapsed: false })}
        {slots.renderSessionList?.({ maxItems: 10 })}
        {children}
      </div>
    );
  };
  return {
    MainLayout: ({
      children,
      composition: Composition = ({ children: content }: { children: React.ReactNode }) => content,
    }: {
      children: React.ReactNode;
      composition?: React.ComponentType<{ children: React.ReactNode }>;
    }) => (
      <Composition>
        <Sidebar>{children}</Sidebar>
      </Composition>
    ),
  };
});

vi.mock("@/features/chat/sessions/ChatSessionList", async () => {
  const { useUserSetting } = await import("@/hooks/useUserSetting");
  return {
    ChatSessionList: () => {
      useUserSetting();
      return <div data-testid="session-list" />;
    },
  };
});

vi.mock("@/features/chat/sessions/ChatSessionQuickActions", async () => {
  const { useUserSetting } = await import("@/hooks/useUserSetting");
  return {
    ChatSessionQuickActions: () => {
      useUserSetting();
      return <div data-testid="session-quick-actions" />;
    },
  };
});

import { APPLICATION_ROUTE_COMPOSITION, renderApplicationRoute } from "./application-route-composition";
import { ROUTES } from "./constants/routes.gen";

const renderLicensesRoute = () => {
  const route = APPLICATION_ROUTE_COMPOSITION.find((candidate) => candidate.path === ROUTES.LICENSES);
  if (!route) throw new Error("licenses route is not registered");
  return render(
    <MemoryRouter initialEntries={[ROUTES.LICENSES]}>
      {renderApplicationRoute({ ...route, element: <div data-testid="page-body" /> })}
    </MemoryRouter>,
  );
};

afterEach(() => {
  cleanup();
  authState.isAuthenticated = false;
  authState.isLoading = false;
});

describe("public main-shell route sidebar", () => {
  it("renders the page without the user-scoped session list for a signed-out visitor", async () => {
    renderLicensesRoute();

    expect(await screen.findByTestId("page-body")).toBeInTheDocument();
    expect(screen.queryByTestId("session-list")).not.toBeInTheDocument();
    expect(screen.queryByTestId("session-quick-actions")).not.toBeInTheDocument();
    expect(screen.queryByText(/Something went wrong/)).not.toBeInTheDocument();
  });

  it("keeps the session list for a signed-in visitor", async () => {
    authState.isAuthenticated = true;
    renderLicensesRoute();

    expect(await screen.findByTestId("session-list")).toBeInTheDocument();
    expect(screen.getByTestId("page-body")).toBeInTheDocument();
  });
});
