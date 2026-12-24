import { act, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { STORAGE_KEYS } from "@/constants/cache";
import { createMediaQueryListEvent } from "@/test/utils/typed-test-fixtures";
import {
  getLatestDesktopSidebarCall,
  getLatestMobileSidebarCall,
  mockStorage,
  renderMainLayout,
  setMatchMedia,
  setUnsupportedMatchMedia,
  sidebarCalls,
} from "./MainLayout.testUtils";

describe("MainLayout layout", () => {
  it("provides one global mobile navigation trigger for every shell page", () => {
    setMatchMedia(false);
    renderMainLayout({ initialEntries: ["/settings"] });

    expect(screen.getByRole("button", { name: "common.actions.openNavigation" })).toBeInTheDocument();
  });

  it("Content Area has overflow-hidden so child pages control their own scroll", () => {
    renderMainLayout({ children: <div data-testid="page-child">page content</div> });

    const child = screen.getByTestId("page-child");
    const contentArea = child.parentElement;
    expect(contentArea).toHaveClass("min-h-0", "overflow-hidden");
    expect(contentArea?.parentElement).toHaveClass("min-h-0");
  });

  it("renders children and toggles sidebar state", () => {
    renderMainLayout();

    expect(screen.getByText("page content")).toBeInTheDocument();
    expect(sidebarCalls.some((call) => call.forceVisible)).toBe(true);
    expect(getLatestDesktopSidebarCall()?.isPinned).toBe(true);

    act(() => {
      getLatestDesktopSidebarCall()?.onPinnedChange?.(false);
    });

    expect(getLatestDesktopSidebarCall()?.isPinned).toBe(false);
  });

  it("keeps the layout free of fixed mobile header padding", () => {
    const { container } = renderMainLayout();

    expect(container.querySelector("main")).not.toHaveClass("pt-12");
  });

  it("persists sidebar collapsed state to localStorage", () => {
    const { unmount } = renderMainLayout();

    expect(getLatestDesktopSidebarCall()?.isPinned).toBe(true);
    expect(mockStorage[STORAGE_KEYS.SIDEBAR_COLLAPSED]).toBeUndefined();

    act(() => {
      getLatestDesktopSidebarCall()?.onPinnedChange?.(false);
    });

    expect(getLatestDesktopSidebarCall()?.isPinned).toBe(false);
    expect(mockStorage[STORAGE_KEYS.SIDEBAR_COLLAPSED]).toBe("true");

    unmount();
    sidebarCalls.length = 0;
    renderMainLayout();

    expect(getLatestDesktopSidebarCall()?.isPinned).toBe(false);
  });

  it("restores sidebar state from localStorage on mount", () => {
    mockStorage[STORAGE_KEYS.SIDEBAR_COLLAPSED] = "true";

    renderMainLayout();

    expect(getLatestDesktopSidebarCall()?.isPinned).toBe(false);

    act(() => {
      getLatestDesktopSidebarCall()?.onPinnedChange?.(true);
    });

    expect(getLatestDesktopSidebarCall()?.isPinned).toBe(true);
    expect(mockStorage[STORAGE_KEYS.SIDEBAR_COLLAPSED]).toBe("false");
  });

  it("keeps responsive layout state without subscribing when the event API is unavailable", () => {
    setUnsupportedMatchMedia(false);

    renderMainLayout({ initialEntries: ["/chat"] });

    const mediaQueries = vi
      .mocked(window.matchMedia)
      .mock.results.map((result) => result.value satisfies MediaQueryList);
    expect(mediaQueries.every((mediaQuery) => mediaQuery.addEventListener === undefined)).toBe(true);
  });

  it("updates isDesktopParametersVisible when media query change event fires and cleans up on unmount", async () => {
    let changeHandler: ((e: MediaQueryListEvent) => void) | null = null;
    const addEventListenerMock = vi.fn().mockImplementation((event, handler) => {
      if (event === "change") {
        changeHandler = handler;
      }
    });
    const removeEventListenerMock = vi.fn();
    let isDesktop = false; // Starts as mobile

    Object.defineProperty(window, "matchMedia", {
      writable: true,
      configurable: true,
      value: vi.fn().mockImplementation((query: string) => ({
        get matches() {
          return isDesktop;
        },
        media: query,
        onchange: null,
        addEventListener: addEventListenerMock,
        removeEventListener: removeEventListenerMock,
        dispatchEvent: vi.fn(),
      })),
    });

    const { unmount } = renderMainLayout({ initialEntries: ["/chat"] });

    // Desktop sidebar should show workflows initially since matches is false (mobile)
    const hasWorkflowsItemInitial = getLatestMobileSidebarCall()?.navigationItems?.some(
      (item) => item.label === "chat.parameters.workflowsTab",
    );
    expect(hasWorkflowsItemInitial).toBe(true);

    // Trigger media query change event to match desktop (matches: true)
    expect(changeHandler).toBeTypeOf("function");
    act(() => {
      isDesktop = true;
      changeHandler!(createMediaQueryListEvent(true));
    });

    // Desktop sidebar should NOT show workflows now since matches is true (desktop parameters visible)
    await waitFor(() => {
      const hasWorkflowsItemAfter = getLatestMobileSidebarCall()?.navigationItems?.some(
        (item) => item.label === "chat.parameters.workflowsTab",
      );
      expect(hasWorkflowsItemAfter).toBe(false);
    });

    // Unmount should remove event listener
    unmount();
    expect(removeEventListenerMock).toHaveBeenCalledWith("change", changeHandler);
  });
});
