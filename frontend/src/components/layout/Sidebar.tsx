import { ChevronRight } from "lucide-react";
import { type PointerEvent as ReactPointerEvent, type ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { Button } from "@/components/ui/button";
import { getRouteDisplayIcon, getRouteDisplayTone } from "@/constants/route-meta";
import { ROUTES } from "@/constants/routes.gen";
import { useAuth } from "@/hooks/auth/useAuth";
import { useNavigationActive } from "@/hooks/useNavigationActive";
import { cn } from "@/lib/utils";
import type { NavigationItem } from "@/types/navigation";
import { type ApplicationSidebarSlots, useApplicationSidebarSlots } from "./application-sidebar-slots";
import { createAdminNavigationItems, createNavigationItems } from "./navigation";
import { SidebarHeader } from "./SidebarHeader";
import { KeyboardShortcutsDialog } from "./sidebar/KeyboardShortcutsDialog";
import { LogoutButton } from "./sidebar/LogoutDialog";
import { NavigationItemRenderer } from "./sidebar/NavigationItem";
import { getSidebarLinkState } from "./sidebar/sidebarLinkState";

interface SidebarProps {
  isPinned: boolean;
  onPinnedChange?: (pinned: boolean) => void;
  onCollapse?: () => void;
  forceVisible?: boolean;
  navigationItems?: NavigationItem[];
  onNavigate?: () => void;
  navTopContent?: ReactNode;
}

interface SidebarFooterActionsProps {
  adminNavigationItem?: NavigationItem;
  collapsed: boolean;
  isActive: (href: string) => boolean;
  settingsLabel: string;
  logoutLabel: string;
}

const SidebarFooterActions = ({
  adminNavigationItem,
  collapsed,
  isActive,
  settingsLabel,
  logoutLabel,
}: SidebarFooterActionsProps) => {
  const AdminIcon = adminNavigationItem?.icon;
  const SettingsIcon = getRouteDisplayIcon(ROUTES.SETTINGS_ROOT);
  const settingsTone = getRouteDisplayTone(ROUTES.SETTINGS_ROOT);
  const adminHref = adminNavigationItem?.href ?? ROUTES.ADMIN_ROOT;
  const adminState = getSidebarLinkState(Boolean(adminNavigationItem && isActive(adminHref)));
  const settingsState = getSidebarLinkState(isActive(ROUTES.SETTINGS_ROOT));

  return (
    <div className={cn("flex gap-1", collapsed ? "flex-col items-center" : "items-center")}>
      <KeyboardShortcutsDialog />
      {adminNavigationItem && AdminIcon ? (
        <Button
          asChild
          variant="ghost"
          size="icon-sm"
          className={cn("text-muted-foreground hover:text-foreground cursor-pointer", adminState.activeClassName)}
          title={adminNavigationItem.label}
        >
          <Link to={adminHref} aria-label={adminNavigationItem.label} aria-current={adminState.ariaCurrent}>
            <AdminIcon className={cn("h-4 w-4", !adminState.ariaCurrent && adminNavigationItem.iconClassName)} />
          </Link>
        </Button>
      ) : null}
      <Button
        asChild
        variant="ghost"
        size="icon-sm"
        className={cn("text-muted-foreground hover:text-foreground cursor-pointer", settingsState.activeClassName)}
        title={settingsLabel}
      >
        <Link to={ROUTES.SETTINGS_ROOT} aria-label={settingsLabel} aria-current={settingsState.ariaCurrent}>
          <SettingsIcon className={cn("h-4 w-4", !settingsState.ariaCurrent && settingsTone.icon)} />
        </Link>
      </Button>
      <LogoutButton className="text-muted-foreground hover:text-foreground" title={logoutLabel} />
    </div>
  );
};

const EMPTY_APPLICATION_SIDEBAR_SLOTS: ApplicationSidebarSlots = {};

export const Sidebar = ({
  isPinned,
  onPinnedChange,
  onCollapse,
  forceVisible = false,
  navigationItems: customNavItems,
  onNavigate,
  navTopContent,
}: SidebarProps) => {
  const { user } = useAuth();
  const { t } = useTranslation();
  const { isActive } = useNavigationActive();
  const providedSidebarSlots = useApplicationSidebarSlots();
  const sidebarSlots = user ? providedSidebarSlots : EMPTY_APPLICATION_SIDEBAR_SLOTS;

  const defaultNavigationItems = createNavigationItems(t, user?.role);
  const adminNavigationItems = createAdminNavigationItems(t, user?.role);
  const visibleItems = customNavItems ?? defaultNavigationItems;
  const adminNavigationItem = adminNavigationItems[0];
  const [isPeekOpen, setIsPeekOpen] = useState(false);
  const openOverlaysRef = useRef(new Set<string>());
  const suppressedPeekLeaveRef = useRef(false);
  const previousPanelStateRef = useRef({ isPinned, isPeekOpen });

  const handleOverlayOpenChange = useCallback((overlayId: string, open: boolean) => {
    const wasOpen = openOverlaysRef.current.has(overlayId);
    if (wasOpen === open) return;
    if (open) {
      openOverlaysRef.current.add(overlayId);
      return;
    }
    openOverlaysRef.current.delete(overlayId);
    if (openOverlaysRef.current.size === 0 && suppressedPeekLeaveRef.current) {
      suppressedPeekLeaveRef.current = false;
      if (!isPinned) setIsPeekOpen(false);
    }
  }, [isPinned]);

  useEffect(() => {
    const previous = previousPanelStateRef.current;
    if (previous.isPinned !== isPinned || previous.isPeekOpen !== isPeekOpen) {
      openOverlaysRef.current.clear();
      suppressedPeekLeaveRef.current = false;
      previousPanelStateRef.current = { isPinned, isPeekOpen };
    }
  });

  const handlePeekEnter = () => {
    suppressedPeekLeaveRef.current = false;
    if (!isPinned) setIsPeekOpen(true);
  };

  const handlePeekLeave = () => {
    if (isPinned) return;
    if (openOverlaysRef.current.size > 0) {
      suppressedPeekLeaveRef.current = true;
      return;
    }
    setIsPeekOpen(false);
  };

  const handlePanelPointerEnter = (event: ReactPointerEvent<HTMLElement>) => {
    if (!event.currentTarget.contains(event.target as Node)) return;
    suppressedPeekLeaveRef.current = false;
  };

  const handlePinToggle = () => {
    if (isPinned) setIsPeekOpen(true);
    onPinnedChange?.(!isPinned);
  };

  const handleCollapse = () => {
    setIsPeekOpen(false);
    if (isPinned) {
      onPinnedChange?.(false);
    }
    onCollapse?.();
  };

  const renderNavigation = (collapsed: boolean, includeSessionList: boolean) => (
    <div className="flex min-h-0 flex-1 flex-col">
      <nav data-testid="sidebar-navigation-region" className="min-h-0 overflow-y-auto p-2">
        {!collapsed && navTopContent ? <div className="mb-2">{navTopContent}</div> : null}
        <ul className="space-y-1">
          {visibleItems.map((item) => (
            <NavigationItemRenderer
              key={item.label}
              item={item}
              isActive={isActive}
              collapsed={collapsed}
              onNavigate={onNavigate}
            />
          ))}
        </ul>

        <div className="my-2 border-t border-border" />

        {sidebarSlots.renderQuickActions?.({ onNavigate, collapsed })}
      </nav>

      {includeSessionList ? (
        <section
          data-testid="sidebar-session-region"
          aria-label={t("chat.sessions.title")}
          className="flex min-h-0 flex-1 flex-col border-t border-border px-2 pb-2 pt-2"
        >
          {sidebarSlots.renderSessionList?.({
            maxItems: 10,
            onNavigate,
            departureCommand: sidebarSlots.departureCommand,
            onOverlayOpenChange: handleOverlayOpenChange,
          })}
        </section>
      ) : null}
    </div>
  );

  const renderFooter = (collapsed: boolean) =>
    user ? (
      <div
        className={cn(
          "border-t border-border p-4 flex-shrink-0",
          collapsed ? "flex justify-center" : "flex items-center justify-between gap-2",
        )}
      >
        {!collapsed && (
          <div className="flex-1 min-w-0">
            <p className="text-sm font-medium text-foreground truncate">{user.username}</p>
            <p className="text-xs text-muted-foreground">{user.role}</p>
          </div>
        )}
        <SidebarFooterActions
          adminNavigationItem={adminNavigationItem}
          collapsed={collapsed}
          isActive={isActive}
          settingsLabel={t("navigation.settings")}
          logoutLabel={t("common.actions.logout")}
        />
      </div>
    ) : null;

  const expandedPanel = (
    <div className="bg-card border border-border rounded-lg h-full flex flex-col overflow-hidden">
      <SidebarHeader
        isPinned={isPinned}
        isPeekOpen={isPeekOpen}
        onPinToggle={onPinnedChange ? handlePinToggle : undefined}
        onCollapse={handleCollapse}
        notificationBell={sidebarSlots.notificationBell}
      />
      {renderNavigation(false, true)}
      {renderFooter(false)}
    </div>
  );

  const rail =
    !isPinned && !isPeekOpen ? (
      <div
        className="relative z-40 bg-card border border-border rounded-lg h-full flex flex-col overflow-hidden"
        data-testid="sidebar-rail"
      >
        <SidebarHeader
          isPinned={false}
          onPinToggle={handlePinToggle}
          onPeekEnter={handlePeekEnter}
          notificationBell={sidebarSlots.notificationBell}
        />
        {renderNavigation(true, false)}
        {renderFooter(true)}
      </div>
    ) : null;

  const peekHandle = (
    <div
      className={cn(
        "absolute right-0 top-1/2 z-50 flex h-16 w-4 -translate-y-1/2 cursor-ew-resize items-center justify-center rounded-l-md border border-border bg-muted-foreground/70 text-background transition-colors hover:bg-primary hover:text-primary-foreground",
        isPinned && "hidden",
        isPeekOpen && "opacity-0",
      )}
      data-testid="sidebar-peek-handle"
      title={t("navigation.peekSidebar")}
      aria-hidden="true"
      onPointerEnter={handlePeekEnter}
    >
      <ChevronRight className="h-3 w-3" />
    </div>
  );

  return (
    <section
      aria-label={t("navigation.application")}
      data-testid="sidebar"
      data-sidebar-state={isPinned ? "pinned" : isPeekOpen ? "peek" : "rail"}
      onPointerEnter={handlePanelPointerEnter}
      onPointerLeave={handlePeekLeave}
      className={cn(
        "relative h-full flex-shrink-0 transition-[width] duration-300 overflow-visible",
        forceVisible ? "flex" : "hidden md:flex",
        isPinned ? "w-64" : "w-16",
      )}
    >
      {rail}
      {peekHandle}
      {isPinned || isPeekOpen ? (
        <div className="absolute inset-y-0 left-0 z-30 h-full w-64" data-testid="sidebar-expanded">
          {expandedPanel}
        </div>
      ) : null}
    </section>
  );
};
