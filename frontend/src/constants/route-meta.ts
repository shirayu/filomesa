import {
  Activity,
  Archive,
  Bell,
  Cpu,
  FileDown,
  FileUp,
  HardDrive,
  HardDriveDownload,
  HardDriveUpload,
  ImportIcon,
  Info,
  Keyboard,
  KeyRound,
  KeySquare,
  MessageSquare,
  MonitorSmartphone,
  Palette,
  Radio,
  Scale,
  Server,
  Settings,
  Shield,
  UserRound,
  Users,
} from "lucide-react";
import type { ComponentType } from "react";
import { ROUTES, type Route } from "./routes.gen";
import { VISUAL_CATEGORIES, type VisualCategory } from "./visual-categories";

export const ADMIN_SHORTCUT_GROUPS = [
  {
    groupId: "access",
    titleKey: "admin.dashboard.shortcuts.access.title",
    items: [ROUTES.ADMIN_USERS, ROUTES.ADMIN_API_KEYS],
  },
  {
    groupId: "models",
    titleKey: "admin.dashboard.shortcuts.models.title",
    items: [ROUTES.ADMIN_PROVIDERS, ROUTES.ADMIN_LLM_CATALOG],
  },
  {
    groupId: "media",
    titleKey: "admin.dashboard.shortcuts.media.title",
    items: [
      ROUTES.ADMIN_MEDIA_ORPHANS,
      ROUTES.ADMIN_MEDIA_SCAN_ROOT,
      ROUTES.ADMIN_MEDIA_ACTIVE,
      ROUTES.ADMIN_MEDIA_SETTINGS,
      ROUTES.ADMIN_MEDIA_EXPORT_SETTINGS,
    ],
  },
  {
    groupId: "adminSettings",
    titleKey: "admin.dashboard.shortcuts.adminSettings.title",
    items: [ROUTES.ADMIN_MAINTENANCE_SETTINGS, ROUTES.ADMIN_CHAT_STREAMING_SETTINGS],
  },
  {
    groupId: "adminInformation",
    titleKey: "admin.dashboard.shortcuts.adminInformation.title",
    items: [ROUTES.ADMIN_INFO, ROUTES.ADMIN_SYSTEM_INFO],
  },
] as const;

export type AdminShortcutRoute = (typeof ADMIN_SHORTCUT_GROUPS)[number]["items"][number];

export interface RouteDisplayMeta {
  icon?: ComponentType<{ className?: string }>;
  category: VisualCategory;
  labelKey: string;
}

export const ROUTE_DISPLAY_META = {
  [ROUTES.CHAT]: {
    category: "chat",
    labelKey: "chat.actions.newChat",
  },
  [ROUTES.CHAT_HISTORY]: {
    category: "history",
    labelKey: "chat.sessions.title",
  },
  [ROUTES.EXPORTS]: {
    icon: Archive,
    category: "history",
    labelKey: "navigation.exports",
  },
  [ROUTES.CHAT_IMPORT]: {
    icon: ImportIcon,
    category: "history",
    labelKey: "navigation.chatImport",
  },
  [ROUTES.NOTIFICATIONS]: {
    icon: Bell,
    category: "settings",
    labelKey: "notifications.center.title",
  },
  [ROUTES.KEYBOARD_SHORTCUTS]: {
    icon: Keyboard,
    category: "settings",
    labelKey: "chat.shortcuts.title",
  },
  [ROUTES.LICENSES]: {
    icon: Scale,
    category: "information",
    labelKey: "licenses.title",
  },
  [ROUTES.MEDIA]: {
    category: "media",
    labelKey: "navigation.myMedia",
  },
  [ROUTES.MODELS_ROOT]: {
    category: "models",
    labelKey: "models.area.title",
  },
  [ROUTES.MODELS_LABELS]: {
    category: "models",
    labelKey: "models.area.tabs.labels",
  },
  [ROUTES.MODELS_LABEL_GROUPS]: {
    category: "models",
    labelKey: "models.area.tabs.labelGroups",
  },
  [ROUTES.MODELS_ANNOTATIONS_ROOT]: {
    category: "models",
    labelKey: "models.area.tabs.copyAnnotations",
  },
  [ROUTES.MODELS_ANNOTATIONS_ORPHANS]: {
    category: "models",
    labelKey: "models.area.tabs.orphansAnnotations",
  },
  [ROUTES.SETTINGS_ROOT]: {
    category: "settings",
    labelKey: "navigation.settings",
  },
  [ROUTES.SETTINGS_PROFILE_ROOT]: {
    icon: UserRound,
    category: "settingsAccount",
    labelKey: "userSettings.dashboard.cards./settings/profile.title",
  },
  [ROUTES.SETTINGS_PASSWORD_ROOT]: {
    icon: KeyRound,
    category: "settingsAccount",
    labelKey: "userSettings.dashboard.cards./settings/password.title",
  },
  [ROUTES.SETTINGS_SESSIONS_ROOT]: {
    icon: MonitorSmartphone,
    category: "settingsAccount",
    labelKey: "userSettings.dashboard.cards./settings/sessions.title",
  },
  [ROUTES.SETTINGS_DISPLAY_ROOT]: {
    icon: Palette,
    category: "settingsExperience",
    labelKey: "userSettings.dashboard.cards./settings/display.title",
  },
  [ROUTES.SETTINGS_CHAT_ROOT]: {
    icon: MessageSquare,
    category: "settingsExperience",
    labelKey: "userSettings.dashboard.cards./settings/chat.title",
  },
  [ROUTES.SETTINGS_TITLE_GENERATION_ROOT]: {
    icon: Cpu,
    category: "settingsExperience",
    labelKey: "userSettings.dashboard.cards./settings/title-generation.title",
  },
  [ROUTES.SETTINGS_ATTACHMENTS_ROOT]: {
    icon: HardDrive,
    category: "settingsExperience",
    labelKey: "userSettings.dashboard.cards./settings/media.title",
  },
  [ROUTES.SETTINGS_MEDIA_ROOT]: {
    icon: HardDrive,
    category: "settingsExperience",
    labelKey: "userSettings.dashboard.cards./settings/media.title",
  },
  [ROUTES.SETTINGS_NOTIFICATIONS_ROOT]: {
    icon: Bell,
    category: "settingsRuntime",
    labelKey: "userSettings.dashboard.cards./settings/notifications.title",
  },
  [ROUTES.SETTINGS_EXPORT_ROOT]: {
    icon: FileDown,
    category: "settingsData",
    labelKey: "userSettings.exportImport.export.title",
  },
  [ROUTES.SETTINGS_IMPORT_ROOT]: {
    icon: FileUp,
    category: "settingsData",
    labelKey: "userSettings.exportImport.import.title",
  },
  [ROUTES.ADMIN_ROOT]: {
    icon: Shield,
    category: "operations",
    labelKey: "navigation.admin",
  },
  [ROUTES.ADMIN_USERS]: {
    icon: Users,
    category: "access",
    labelKey: "admin.dashboard.shortcuts.items.users",
  },
  [ROUTES.ADMIN_API_KEYS]: {
    icon: KeySquare,
    category: "access",
    labelKey: "admin.dashboard.shortcuts.items.apiKeys",
  },
  [ROUTES.ADMIN_PROVIDERS]: {
    icon: Server,
    category: "models",
    labelKey: "admin.dashboard.shortcuts.items.providers",
  },
  [ROUTES.ADMIN_LLM_CATALOG]: {
    icon: Cpu,
    category: "models",
    labelKey: "admin.dashboard.shortcuts.items.llmCatalog",
  },
  [ROUTES.ADMIN_MEDIA_ORPHANS]: {
    icon: HardDrive,
    category: "media",
    labelKey: "admin.dashboard.shortcuts.items.mediaOrphans",
  },
  [ROUTES.ADMIN_MEDIA_SCAN_ROOT]: {
    icon: HardDriveDownload,
    category: "media",
    labelKey: "admin.dashboard.shortcuts.items.mediaScanRuns",
  },
  [ROUTES.ADMIN_MEDIA_ACTIVE]: {
    icon: HardDriveUpload,
    category: "media",
    labelKey: "admin.dashboard.shortcuts.items.mediaActive",
  },
  [ROUTES.ADMIN_MEDIA_SETTINGS]: {
    icon: Settings,
    category: "media",
    labelKey: "admin.dashboard.shortcuts.items.mediaSettings",
  },
  [ROUTES.ADMIN_MEDIA_EXPORT_SETTINGS]: {
    icon: HardDriveDownload,
    category: "media",
    labelKey: "admin.dashboard.shortcuts.items.exportSettings",
  },
  [ROUTES.ADMIN_MEDIA_ROOT]: {
    icon: HardDrive,
    category: "media",
    labelKey: "admin.media.links.maintenance",
  },
  [ROUTES.ADMIN_INFO]: {
    icon: Info,
    category: "information",
    labelKey: "admin.dashboard.shortcuts.items.info",
  },
  [ROUTES.ADMIN_MAINTENANCE_SETTINGS]: {
    icon: Settings,
    category: "settingsRuntime",
    labelKey: "admin.dashboard.shortcuts.items.maintenanceSettings",
  },
  [ROUTES.ADMIN_CHAT_STREAMING_SETTINGS]: {
    icon: Radio,
    category: "settingsRuntime",
    labelKey: "admin.dashboard.shortcuts.items.chatStreamingSettings",
  },
  [ROUTES.ADMIN_SYSTEM_INFO]: {
    icon: Activity,
    category: "information",
    labelKey: "admin.dashboard.shortcuts.items.systemInfo",
  },
} as const satisfies Partial<Record<Route, RouteDisplayMeta>>;

export type RouteWithDisplayMeta = keyof typeof ROUTE_DISPLAY_META;

const getRouteDisplayMeta = (route: RouteWithDisplayMeta): RouteDisplayMeta => ROUTE_DISPLAY_META[route];

export const getRouteDisplayIcon = (route: RouteWithDisplayMeta): ComponentType<{ className?: string }> => {
  const meta = getRouteDisplayMeta(route);
  return meta.icon ?? VISUAL_CATEGORIES[meta.category].icon;
};

export const getRouteDisplayCategory = (route: RouteWithDisplayMeta): VisualCategory =>
  getRouteDisplayMeta(route).category;

export const getRouteDisplayTone = (route: RouteWithDisplayMeta) =>
  VISUAL_CATEGORIES[getRouteDisplayCategory(route)].tone;
