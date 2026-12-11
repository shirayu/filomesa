import { describe, expect, it } from "vitest";
import { checkSource } from "./check-application-route-composition";

const appRoutes = `
import { Route, Routes } from "react-router";
import { APPLICATION_ROUTE_COMPOSITION, renderApplicationRoute } from "@/application-route-composition";
export function AppRoutes() {
  return <Routes>{APPLICATION_ROUTE_COMPOSITION.map((route) => (
    <Route key={route.id} path={route.path} element={renderApplicationRoute(route)} />
  ))}</Routes>;
}
`;

describe("check-application-route-composition", () => {
  it("accepts the composition renderer", () => {
    expect(checkSource("/repo", "/repo/frontend/src/AppRoutes.tsx", appRoutes)).toEqual([]);
  });

  it("rejects an ad hoc route mutation", () => {
    const mutated = appRoutes.replace("<Routes>", '<Routes><Route path="/untracked" element={null} />');
    expect(checkSource("/repo", "/repo/frontend/src/AppRoutes.tsx", mutated).map((item) => item.message)).toEqual([
      "expected one Route registration, found 2",
      "Route registration must be inside APPLICATION_ROUTE_COMPOSITION.map",
      "Route registration must receive path from the composition callback",
    ]);
  });
});
