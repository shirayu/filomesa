import { createElement } from "react";
import { getRouteDisplayIcon, type RouteWithDisplayMeta } from "@/constants/route-meta";

/** Renders a route's icon from the static route table without declaring a component during render. */
export const RouteDisplayIcon = ({ route, className }: { route: RouteWithDisplayMeta; className?: string }) =>
  createElement(getRouteDisplayIcon(route), { className });
