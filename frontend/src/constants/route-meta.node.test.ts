import { globSync, readFileSync } from "node:fs";
import { relative } from "node:path";
import { Activity, Info, Radio, Settings } from "lucide-react";
import { describe, expect, it } from "vitest";
import { ADMIN_SHORTCUT_GROUPS, ROUTE_DISPLAY_META, type RouteDisplayMeta } from "./route-meta";
import { ROUTES } from "./routes.gen";
import { VISUAL_CATEGORIES } from "./visual-categories";

const ICON_NAMES = new Map<RouteDisplayMeta["icon"], string>([
  [Settings, "Settings"],
  [Radio, "Radio"],
  [Info, "Info"],
  [Activity, "Activity"],
]);

const DISPLAY_META_BY_ROUTE = ROUTE_DISPLAY_META;

const ROUTE_CONST_BY_NAME = Object.fromEntries(Object.entries(ROUTES).map(([name, route]) => [name, route]));
const ROUTE_LINK_PATTERN = /\b(?:to|href)\s*=\s*\{\s*ROUTES\.([A-Z0-9_]+)\s*\}|\bhref\s*:\s*ROUTES\.([A-Z0-9_]+)/g;
const ROUTE_META_EXEMPTIONS = new Set<string>([ROUTES.LOGIN, ROUTES.ROOT]);
const ADMIN_SHORTCUT_EXEMPTIONS = new Set<string>([ROUTES.ADMIN_ROOT, ROUTES.ADMIN_MEDIA_ROOT]);
const ROUTE_META_SCAN_EXCLUSIONS = ["frontend/src/constants/routes.gen.ts", "frontend/src/types/api/"];

const findLinkedRoutes = () => {
  const files = globSync("frontend/src/**/*.{ts,tsx}", { cwd: process.cwd() }).filter(
    (file) => !ROUTE_META_SCAN_EXCLUSIONS.some((exclusion) => file.startsWith(exclusion)),
  );
  const linkedRoutes = new Map<string, Set<string>>();

  for (const file of files) {
    const source = readFileSync(file, "utf8");
    for (const match of source.matchAll(ROUTE_LINK_PATTERN)) {
      const routeName = match[1] ?? match[2];
      const route = ROUTE_CONST_BY_NAME[routeName];
      if (!route || ROUTE_META_EXEMPTIONS.has(route)) {
        continue;
      }
      const locations = linkedRoutes.get(route) ?? new Set<string>();
      locations.add(relative(process.cwd(), file));
      linkedRoutes.set(route, locations);
    }
  }

  return linkedRoutes;
};

describe("route display metadata", () => {
  it("defines metadata for every admin shortcut route", () => {
    for (const group of ADMIN_SHORTCUT_GROUPS) {
      for (const route of group.items) {
        expect(ROUTE_DISPLAY_META[route]).toBeDefined();
      }
    }
  });

  it("includes every admin route in a dashboard shortcut group", () => {
    const groupedRoutes = new Set<string>(ADMIN_SHORTCUT_GROUPS.flatMap((group) => group.items));
    const missing = Object.entries(ROUTE_DISPLAY_META)
      .filter(([route]) => route.startsWith("/admin"))
      .filter(([route]) => !ADMIN_SHORTCUT_EXEMPTIONS.has(route) && !groupedRoutes.has(route))
      .map(([route]) => route);

    expect(missing).toEqual([]);
  });

  it("classifies Settings and Information routes with literal metadata", () => {
    const expected = {
      [ROUTES.ADMIN_MAINTENANCE_SETTINGS]: {
        category: "settingsRuntime",
        icon: "Settings",
        labelKey: "admin.dashboard.shortcuts.items.maintenanceSettings",
      },
      [ROUTES.ADMIN_CHAT_STREAMING_SETTINGS]: {
        category: "settingsRuntime",
        icon: "Radio",
        labelKey: "admin.dashboard.shortcuts.items.chatStreamingSettings",
      },
      [ROUTES.ADMIN_INFO]: {
        category: "information",
        icon: "Info",
        labelKey: "admin.dashboard.shortcuts.items.info",
      },
      [ROUTES.ADMIN_SYSTEM_INFO]: {
        category: "information",
        icon: "Activity",
        labelKey: "admin.dashboard.shortcuts.items.systemInfo",
      },
    };
    const routes = [
      ROUTES.ADMIN_MAINTENANCE_SETTINGS,
      ROUTES.ADMIN_CHAT_STREAMING_SETTINGS,
      ROUTES.ADMIN_INFO,
      ROUTES.ADMIN_SYSTEM_INFO,
    ] as const;
    const actual = Object.fromEntries(
      routes.map((route) => {
        const meta: RouteDisplayMeta = ROUTE_DISPLAY_META[route];
        return [route, { category: meta.category, icon: ICON_NAMES.get(meta.icon), labelKey: meta.labelKey }];
      }),
    );

    expect(actual).toEqual(expected);
  });

  it("groups admin shortcuts into Settings and Information", () => {
    const groups = ADMIN_SHORTCUT_GROUPS.filter((g) => g.groupId.startsWith("admin")).map((g) => [
      g.groupId,
      g.titleKey,
      g.items,
    ]);

    expect(groups).toEqual([
      [
        "adminSettings",
        "admin.dashboard.shortcuts.adminSettings.title",
        [ROUTES.ADMIN_MAINTENANCE_SETTINGS, ROUTES.ADMIN_CHAT_STREAMING_SETTINGS],
      ],
      [
        "adminInformation",
        "admin.dashboard.shortcuts.adminInformation.title",
        [ROUTES.ADMIN_INFO, ROUTES.ADMIN_SYSTEM_INFO],
      ],
    ]);
  });

  it("uses declared visual categories for route tones", () => {
    for (const meta of Object.values(ROUTE_DISPLAY_META)) {
      expect(VISUAL_CATEGORIES[meta.category]).toBeDefined();
    }
  });

  it("defines display metadata for linked routes", () => {
    const missing = [...findLinkedRoutes()]
      .filter(([route]) => !(route in DISPLAY_META_BY_ROUTE))
      .map(([route, files]) => `${route}: ${[...files].sort().join(", ")}`);

    expect(missing).toEqual([]);
  });
});
