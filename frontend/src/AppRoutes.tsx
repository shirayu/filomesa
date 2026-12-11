import { Route, Routes } from "react-router";
import { APPLICATION_ROUTE_COMPOSITION, renderApplicationRoute } from "@/application-route-composition";

export function AppRoutes() {
  return (
    <Routes>
      {APPLICATION_ROUTE_COMPOSITION.map((route) => (
        <Route key={route.id} path={route.path} element={renderApplicationRoute(route)} />
      ))}
    </Routes>
  );
}
