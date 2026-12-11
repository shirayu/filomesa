import { ClipboardList, List, MessageSquareDashed, PlusCircle, Workflow } from "lucide-react";
import { getRouteDisplayIcon, ROUTE_DISPLAY_META } from "@/constants/route-meta";
import { VISUAL_CATEGORIES, type VisualCategory } from "@/constants/visual-categories";
import { buildChatUrl } from "@/lib/chatUrl";
import { USER_ROLE, type UserRole } from "@/types/api/contracts.gen";
import { ROUTES } from "../../constants/routes.gen";
import type { NavigationItem } from "../../types/navigation";

interface RawNavigationItem {
  label: (t: (key: string) => string) => string;
  icon: React.ComponentType<{ className?: string }>;
  category?: VisualCategory;
  href?: string;
  permissions: UserRole[];
}

const NAVIGATION_CONFIG: RawNavigationItem[] = [
  {
    label: (t) => t("chat.actions.newChat"),
    icon: PlusCircle,
    category: ROUTE_DISPLAY_META[ROUTES.CHAT].category,
    href: buildChatUrl(),
    permissions: [USER_ROLE.USER, USER_ROLE.ADMIN],
  },
  {
    label: (t) => t("chat.actions.newTempChat"),
    icon: MessageSquareDashed,
    category: ROUTE_DISPLAY_META[ROUTES.CHAT].category,
    href: buildChatUrl({ temp: true }),
    permissions: [USER_ROLE.USER, USER_ROLE.ADMIN],
  },
];

const ADMIN_NAVIGATION_CONFIG: RawNavigationItem[] = [
  {
    label: (t) => t("navigation.admin"),
    icon: getRouteDisplayIcon(ROUTES.ADMIN_ROOT),
    category: ROUTE_DISPLAY_META[ROUTES.ADMIN_ROOT].category,
    href: ROUTES.ADMIN_ROOT,
    permissions: [USER_ROLE.ADMIN],
  },
];

function hasPermission(item: RawNavigationItem, userRole?: string): boolean {
  return !userRole || item.permissions.some((permission) => permission === userRole);
}

function transformItem(item: RawNavigationItem, t: (key: string) => string): NavigationItem {
  return {
    label: item.label(t),
    icon: item.icon,
    iconClassName: item.category ? VISUAL_CATEGORIES[item.category].tone.icon : undefined,
    href: item.href,
  };
}

export function createNavigationItems(t: (key: string) => string, userRole?: string): NavigationItem[] {
  return NAVIGATION_CONFIG.filter((item) => hasPermission(item, userRole)).map((item) => transformItem(item, t));
}

export function createAdminNavigationItems(t: (key: string) => string, userRole?: string): NavigationItem[] {
  return ADMIN_NAVIGATION_CONFIG.filter((item) => hasPermission(item, userRole)).map((item) => transformItem(item, t));
}

interface BuildSidebarNavigationItemsParams {
  isChatWorkspacePage: boolean;
  isDesktopParametersVisible: boolean;
  isSidebarCollapsed: boolean;
  currentChatHref: string;
  onOpenWorkflows: () => void;
  onOpenExecution: () => void;
  onOpenLog: () => void;
  onOpenOutline: () => void;
}

export function buildSidebarNavigationItems(
  navigationItems: NavigationItem[],
  params: BuildSidebarNavigationItemsParams,
  t: (key: string) => string,
): NavigationItem[] {
  const {
    isChatWorkspacePage,
    isDesktopParametersVisible,
    isSidebarCollapsed,
    currentChatHref,
    onOpenWorkflows,
    onOpenExecution,
    onOpenLog,
    onOpenOutline,
  } = params;

  if (!isChatWorkspacePage || isDesktopParametersVisible || isSidebarCollapsed) {
    return navigationItems;
  }

  const extraItems: NavigationItem[] = [
    {
      label: t("chat.parameters.workflowsTab"),
      icon: Workflow,
      iconClassName: VISUAL_CATEGORIES.models.tone.icon,
      href: `${currentChatHref}#workflows`,
      onClick: onOpenWorkflows,
    },
    {
      label: t("chat.parameters.executionTab"),
      icon: ClipboardList,
      iconClassName: VISUAL_CATEGORIES.operations.tone.icon,
      href: `${currentChatHref}#execution`,
      onClick: onOpenExecution,
    },
    {
      label: t("chat.parameters.logTab"),
      icon: ClipboardList,
      iconClassName: VISUAL_CATEGORIES.operations.tone.icon,
      href: `${currentChatHref}#debug-log`,
      onClick: onOpenLog,
    },
    {
      label: t("chat.parameters.outlineTab"),
      icon: List,
      iconClassName: VISUAL_CATEGORIES.operations.tone.icon,
      href: `${currentChatHref}#outline`,
      onClick: onOpenOutline,
    },
  ];

  const tempChatIndex = navigationItems.findIndex((item) => item.label === t("chat.actions.newTempChat"));
  if (tempChatIndex === -1) {
    return [...navigationItems, ...extraItems];
  }

  return [...navigationItems.slice(0, tempChatIndex + 1), ...extraItems, ...navigationItems.slice(tempChatIndex + 1)];
}
