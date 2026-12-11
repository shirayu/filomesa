import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render as baseRender, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { I18nextProvider } from "react-i18next";
import { MemoryRouter, useLocation } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useNavigationLeaveGuard } from "@/hooks/useNavigationLeaveGuard";
import i18n from "@/lib/i18n";
import type { UserResponse } from "@/types/api/types.gen";
import { SettingsSearchTab } from "./SettingsSearchTab";

const mockUseAuth = vi.fn();
vi.mock("@/hooks/auth/useAuth", () => ({
  useAuth: () => mockUseAuth(),
}));

const adminUser: Pick<UserResponse, "role"> = { role: "admin" };
const memberUser: Pick<UserResponse, "role"> = { role: "user" };

const LocationProbe = () => {
  const location = useLocation();
  return <div data-testid="current-path">{location.pathname}</div>;
};

const renderTab = (query: string, onNavigateToResult = vi.fn()) => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const utils = baseRender(
    <I18nextProvider i18n={i18n}>
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/chat"]}>
          <LocationProbe />
          <SettingsSearchTab query={query} onNavigateToResult={onNavigateToResult} />
        </MemoryRouter>
      </QueryClientProvider>
    </I18nextProvider>,
  );
  return { ...utils, onNavigateToResult };
};

describe("SettingsSearchTab", () => {
  beforeEach(() => {
    mockUseAuth.mockReset();
    mockUseAuth.mockReturnValue({ user: adminUser });
  });

  it("renders a route Link for a matching setting field", () => {
    renderTab("time display");

    const link = screen.getByText(/Time Display/).closest("a");
    expect(link).not.toBeNull();
    expect(link?.getAttribute("href")).toBe("/settings/display");
  });

  it("hides admin-kind entries for a non-admin user even when the query matches", () => {
    mockUseAuth.mockReturnValue({ user: memberUser });
    renderTab("users");

    expect(screen.queryByText(/Users/)).not.toBeInTheDocument();
  });

  it("shows admin-kind entries for an admin user", () => {
    renderTab("users");

    expect(screen.getByText(/Users/)).toBeInTheDocument();
  });
});

/**
 * Leave-guard integration: SettingsSearchTab renders ordinary route Links and does not add its
 * own confirmation logic. When some other dirty-form leave guard (matching
 * useUnsavedSettingGuard's document-capture click interception) is active elsewhere in the
 * tree, selecting a settings result must go through that guard's confirmation before navigating,
 * per the "existing leave guard governs unsaved-change confirmation" design decision.
 */
describe("SettingsSearchTab leave-guard integration", () => {
  beforeEach(() => {
    mockUseAuth.mockReset();
    mockUseAuth.mockReturnValue({ user: adminUser });
  });

  // biome-ignore lint/correctness/noComponentHookFactories: This component is scoped to one test fixture.
  const DirtyFormGuardHarness = ({ onNavigateToResult, query }: { onNavigateToResult: () => void; query: string }) => {
    const leaveGuard = useNavigationLeaveGuard({ enabled: true, interceptHistory: false });
    return (
      <div>
        <SettingsSearchTab query={query} onNavigateToResult={onNavigateToResult} />
        {leaveGuard.isLeaveConfirmationOpen ? (
          <div role="alertdialog">
            <button type="button" onClick={() => leaveGuard.confirmLeave()}>
              Discard and continue
            </button>
            <button type="button" onClick={leaveGuard.cancelLeave}>
              Keep editing
            </button>
          </div>
        ) : null}
      </div>
    );
  };

  const renderWithDirtyGuard = (query: string, onNavigateToResult = vi.fn()) => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const utils = baseRender(
      <I18nextProvider i18n={i18n}>
        <QueryClientProvider client={queryClient}>
          <MemoryRouter initialEntries={["/chat"]}>
            <LocationProbe />
            <DirtyFormGuardHarness query={query} onNavigateToResult={onNavigateToResult} />
          </MemoryRouter>
        </QueryClientProvider>
      </I18nextProvider>,
    );
    return { ...utils, onNavigateToResult };
  };

  it("opens the leave-guard confirmation instead of navigating or closing the modal", async () => {
    const user = userEvent.setup();
    const { onNavigateToResult } = renderWithDirtyGuard("time display");

    await user.click(screen.getByText(/Time Display/));

    expect(screen.getByRole("alertdialog")).toBeInTheDocument();
    expect(screen.getByTestId("current-path")).toHaveTextContent("/chat");
    expect(onNavigateToResult).not.toHaveBeenCalled();
  });

  it("replays navigation to the settings destination anchor only after the leave guard is confirmed", async () => {
    // The guard confirms by replaying a real click on the originally-intercepted anchor;
    // downloads are blocked from calling anchor.click() globally (see test/setup.ts), so this
    // test locally allows it to observe the replay target instead of asserting a jsdom-driven
    // route change, which the anchor click stub does not support anyway.
    const clickSpy = vi.fn();
    const originalClick = HTMLAnchorElement.prototype.click;
    HTMLAnchorElement.prototype.click = function click(this: HTMLAnchorElement) {
      clickSpy(this.getAttribute("href"));
    };
    try {
      const user = userEvent.setup();
      renderWithDirtyGuard("time display");

      await user.click(screen.getByText(/Time Display/));
      expect(clickSpy).not.toHaveBeenCalled();

      await user.click(screen.getByRole("button", { name: "Discard and continue" }));

      expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
      expect(clickSpy).toHaveBeenCalledWith("/settings/display");
    } finally {
      HTMLAnchorElement.prototype.click = originalClick;
    }
  });

  it("does nothing to the route when the leave guard is cancelled", async () => {
    const user = userEvent.setup();
    renderWithDirtyGuard("time display");

    await user.click(screen.getByText(/Time Display/));
    await user.click(screen.getByRole("button", { name: "Keep editing" }));

    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(screen.getByTestId("current-path")).toHaveTextContent("/chat");
  });
});
