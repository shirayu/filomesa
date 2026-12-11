import { describe, expect, it } from "vitest";
import routeManifest from "./route-manifest.json";
import { ROUTES } from "./routes.gen";

describe("route manifest", () => {
  it("keeps API key management as the canonical admin access route", () => {
    expect(routeManifest).toContainEqual({ name: "ADMIN_API_KEYS", path: "/admin/api-keys" });
    expect(routeManifest).not.toContainEqual({ name: "ADMIN_TOKENS", path: "/admin/tokens" });
    expect(ROUTES).toHaveProperty("ADMIN_API_KEYS", "/admin/api-keys");
    expect(ROUTES).not.toHaveProperty("ADMIN_TOKENS");
  });

  it("matches the generated route constants", () => {
    const expectedRoutes = Object.fromEntries(routeManifest.map(({ name, path }) => [name, path]));

    expect(ROUTES).toEqual(expectedRoutes);
  });
});
