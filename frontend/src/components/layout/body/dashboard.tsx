import { ArrowRight } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router";
import { RouteDisplayIcon } from "@/components/RouteDisplayIcon";
import type { RouteWithDisplayMeta } from "@/constants/route-meta";
import { getRouteDisplayTone } from "@/constants/route-meta";
import { cn } from "@/lib/utils";
import { DASHBOARD_LAYOUT, SECTION_HEADING } from "../layout-tokens";

type DashboardShortcutGroup = {
  groupId: string;
  title: string;
  description?: string;
  children: ReactNode;
};

type DashboardShortcutGroupListProps = {
  title?: string;
  groups: readonly DashboardShortcutGroup[];
};

export function DashboardShortcutGroupList({ title, groups }: DashboardShortcutGroupListProps) {
  return (
    <div className={DASHBOARD_LAYOUT.groupList.root}>
      {title ? <h2 className={SECTION_HEADING.h2.text}>{title}</h2> : null}
      <div className={DASHBOARD_LAYOUT.groupList.groups}>
        {groups.map((group) => (
          <div key={group.groupId}>
            <div className={DASHBOARD_LAYOUT.groupList.heading}>
              <span className={DASHBOARD_LAYOUT.groupList.title}>{group.title}</span>
              {group.description ? (
                <span className={DASHBOARD_LAYOUT.groupList.description}>{group.description}</span>
              ) : null}
            </div>
            <div className={DASHBOARD_LAYOUT.shortcutGrid.compact}>{group.children}</div>
          </div>
        ))}
      </div>
    </div>
  );
}

type DashboardShortcutCardProps = {
  to: RouteWithDisplayMeta;
  title: string;
  description?: string;
  variant?: "compact" | "standard";
};

export function DashboardShortcutCard({ to, title, description, variant = "standard" }: DashboardShortcutCardProps) {
  const tone = getRouteDisplayTone(to);
  const isCompact = variant === "compact";

  return (
    <Link
      to={to}
      className={cn(
        DASHBOARD_LAYOUT.shortcutCard.root,
        DASHBOARD_LAYOUT.shortcutCard.focus,
        isCompact ? DASHBOARD_LAYOUT.shortcutCard.compact : DASHBOARD_LAYOUT.shortcutCard.standard,
        tone.borderHover,
        tone.focusRing,
      )}
    >
      <div className={cn(DASHBOARD_LAYOUT.shortcutCard.iconSurface, isCompact ? "h-9 w-9" : "h-10 w-10", tone.surface)}>
        <RouteDisplayIcon route={to} className={cn(isCompact ? "h-4 w-4" : "h-5 w-5", tone.icon)} />
      </div>
      <div className="min-w-0 flex-1">
        {isCompact ? (
          <span className={DASHBOARD_LAYOUT.shortcutCard.title}>{title}</span>
        ) : (
          <>
            <h2 className={SECTION_HEADING.h3.text}>{title}</h2>
            {description ? <p className="text-sm text-muted-foreground">{description}</p> : null}
          </>
        )}
      </div>
      <ArrowRight
        className={cn(
          isCompact ? "h-3.5 w-3.5" : "h-4 w-4",
          DASHBOARD_LAYOUT.shortcutCard.arrow,
          isCompact ? "-translate-x-1" : "",
          isCompact ? "opacity-100" : "opacity-0",
        )}
      />
    </Link>
  );
}
