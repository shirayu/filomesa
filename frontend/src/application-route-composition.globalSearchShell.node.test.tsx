import { describe, expect, it } from "vitest";
import { APPLICATION_ROUTE_COMPOSITION } from "./application-route-composition";
import { ROUTES } from "./constants/routes.gen";

/**
 * GlobalSearchProvider (and its Ctrl/Cmd+Shift+F shortcut) is mounted by MainLayout, which
 * `application-route-composition.withShell` only applies to routes with `shell: "main"`. LOGIN
 * is declared with `shell: "none"`, so this is a structural, not incidental, guarantee that the
 * global search shortcut is never bound on the login route. See docs/frontend/architecture/ui.md.
 */
describe("application route shell composition (global search availability)", () => {
  it("does not mount MainLayout (and therefore GlobalSearchProvider) for the login route", () => {
    const loginRoute = APPLICATION_ROUTE_COMPOSITION.find((route) => route.path === ROUTES.LOGIN);
    expect(loginRoute).toBeDefined();
    expect(loginRoute?.shell).toBe("none");
  });

  it("mounts MainLayout for authenticated main-shell routes", () => {
    const chatHistoryRoute = APPLICATION_ROUTE_COMPOSITION.find((route) => route.path === ROUTES.CHAT_HISTORY);
    const settingsRoute = APPLICATION_ROUTE_COMPOSITION.find((route) => route.path === ROUTES.SETTINGS_DISPLAY_ROOT);
    const adminUsersRoute = APPLICATION_ROUTE_COMPOSITION.find((route) => route.path === ROUTES.ADMIN_USERS);

    expect(chatHistoryRoute?.shell).toBe("main");
    expect(settingsRoute?.shell).toBe("main");
    expect(adminUsersRoute?.shell).toBe("main");
  });
});
