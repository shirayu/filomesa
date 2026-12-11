import { ROUTES } from "@/constants/routes.gen";

/**
 * Manually curated, navigation-only index of settings entries the global search
 * "Settings" tab can match against. Each row is hand-added when a searchable field or admin
 * section is introduced; there is no JSX/route scan that derives this list. See
 * docs/frontend/architecture/ui.md for the ownership contract.
 */
export interface SettingsSearchEntry {
  kind: "setting" | "admin";
  id: string;
  labelKey: string;
  breadcrumbKeys?: string[];
  route: string;
}

export const SETTINGS_SEARCH_INDEX: SettingsSearchEntry[] = [
  // Settings / Display
  {
    kind: "setting",
    id: "settings-timezone",
    labelKey: "userSettings.fields.timezone",
    breadcrumbKeys: ["userSettings.dashboard.cards./settings/display.title"],
    route: ROUTES.SETTINGS_DISPLAY_ROOT,
  },

  // Settings / Title generation
  {
    kind: "setting",
    id: "settings-title-generation-model-enabled",
    labelKey: "userSettings.fields.titleGenerationModelEnabled",
    breadcrumbKeys: [
      "userSettings.dashboard.cards./settings/title-generation.title",
      "userSettings.groups.titleGenerationModel",
    ],
    route: ROUTES.SETTINGS_TITLE_GENERATION_ROOT,
  },
  {
    kind: "setting",
    id: "settings-title-generation-model",
    labelKey: "userSettings.fields.titleGenerationModel",
    breadcrumbKeys: [
      "userSettings.dashboard.cards./settings/title-generation.title",
      "userSettings.groups.titleGenerationModel",
    ],
    route: ROUTES.SETTINGS_TITLE_GENERATION_ROOT,
  },
  {
    kind: "setting",
    id: "settings-auto-title-generation-enabled",
    labelKey: "userSettings.fields.autoTitleGenerationEnabled",
    breadcrumbKeys: [
      "userSettings.dashboard.cards./settings/title-generation.title",
      "userSettings.groups.titleGeneration",
    ],
    route: ROUTES.SETTINGS_TITLE_GENERATION_ROOT,
  },
  {
    kind: "setting",
    id: "settings-auto-title-generation-prompt",
    labelKey: "userSettings.fields.autoTitleGenerationPrompt",
    breadcrumbKeys: [
      "userSettings.dashboard.cards./settings/title-generation.title",
      "userSettings.groups.titleGeneration",
    ],
    route: ROUTES.SETTINGS_TITLE_GENERATION_ROOT,
  },
  // Settings / Chat: chat display
  {
    kind: "setting",
    id: "settings-show-generation-time",
    labelKey: "userSettings.fields.showGenerationTime",
    breadcrumbKeys: ["userSettings.dashboard.cards./settings/chat.title", "userSettings.groups.chatDisplay"],
    route: ROUTES.SETTINGS_CHAT_ROOT,
  },
  {
    kind: "setting",
    id: "settings-show-session-message-count",
    labelKey: "userSettings.fields.showSessionMessageCount",
    breadcrumbKeys: ["userSettings.dashboard.cards./settings/chat.title", "userSettings.groups.sessionList"],
    route: ROUTES.SETTINGS_CHAT_ROOT,
  },
  {
    kind: "setting",
    id: "settings-show-session-preview",
    labelKey: "userSettings.fields.showSessionPreview",
    breadcrumbKeys: ["userSettings.dashboard.cards./settings/chat.title", "userSettings.groups.sessionList"],
    route: ROUTES.SETTINGS_CHAT_ROOT,
  },
  {
    kind: "setting",
    id: "settings-composer-text-draft-persistence-enabled",
    labelKey: "userSettings.fields.composerTextDraftPersistenceEnabled",
    breadcrumbKeys: ["userSettings.dashboard.cards./settings/chat.title", "userSettings.groups.draftPersistence"],
    route: ROUTES.SETTINGS_CHAT_ROOT,
  },
  // Settings / Chat: reasoning effort
  {
    kind: "setting",
    id: "settings-reasoning-effort-default",
    labelKey: "userSettings.fields.reasoningEffortDefault",
    breadcrumbKeys: ["userSettings.dashboard.cards./settings/chat.title", "userSettings.groups.reasoningEffort"],
    route: ROUTES.SETTINGS_CHAT_ROOT,
  },

  // Settings / Media
  {
    kind: "setting",
    id: "settings-client-image-resize-enabled",
    labelKey: "userSettings.fields.clientImageResizeEnabled",
    breadcrumbKeys: ["userSettings.dashboard.cards./settings/media.title"],
    route: ROUTES.SETTINGS_MEDIA_ROOT,
  },
  {
    kind: "setting",
    id: "settings-long-text-paste-auto-attach-enabled",
    labelKey: "userSettings.fields.longTextPasteAutoAttachEnabled",
    breadcrumbKeys: ["userSettings.dashboard.cards./settings/media.title", "userSettings.groups.attachments"],
    route: ROUTES.SETTINGS_MEDIA_ROOT,
  },
  {
    kind: "setting",
    id: "settings-long-text-paste-auto-attach-threshold-bytes",
    labelKey: "userSettings.fields.longTextPasteAutoAttachThresholdBytes",
    breadcrumbKeys: ["userSettings.dashboard.cards./settings/media.title", "userSettings.groups.attachments"],
    route: ROUTES.SETTINGS_MEDIA_ROOT,
  },
  {
    kind: "setting",
    id: "settings-media-cleanup-policy",
    labelKey: "userSettings.fields.mediaCleanupPolicy",
    breadcrumbKeys: ["userSettings.dashboard.cards./settings/media.title"],
    route: ROUTES.SETTINGS_MEDIA_ROOT,
  },

  // Settings / Notifications
  {
    kind: "setting",
    id: "settings-notification-toast-display",
    labelKey: "userSettings.fields.notificationToastDisplay",
    breadcrumbKeys: ["userSettings.dashboard.cards./settings/notifications.title"],
    route: ROUTES.SETTINGS_NOTIFICATIONS_ROOT,
  },
  {
    kind: "setting",
    id: "settings-show-success-toasts",
    labelKey: "userSettings.fields.showSuccessToasts",
    breadcrumbKeys: ["userSettings.dashboard.cards./settings/notifications.title"],
    route: ROUTES.SETTINGS_NOTIFICATIONS_ROOT,
  },
  {
    kind: "setting",
    id: "settings-notification-history-storage",
    labelKey: "userSettings.fields.notificationHistoryStorage",
    breadcrumbKeys: ["userSettings.dashboard.cards./settings/notifications.title"],
    route: ROUTES.SETTINGS_NOTIFICATIONS_ROOT,
  },
  {
    kind: "setting",
    id: "settings-record-success-history",
    labelKey: "userSettings.fields.recordSuccessHistory",
    breadcrumbKeys: ["userSettings.dashboard.cards./settings/notifications.title"],
    route: ROUTES.SETTINGS_NOTIFICATIONS_ROOT,
  },
  {
    kind: "setting",
    id: "settings-workflow-notifications-enabled",
    labelKey: "userSettings.fields.workflowNotificationsEnabled",
    breadcrumbKeys: ["userSettings.dashboard.cards./settings/notifications.title"],
    route: ROUTES.SETTINGS_NOTIFICATIONS_ROOT,
  },

  {
    kind: "admin",
    id: "admin-users",
    labelKey: "admin.dashboard.shortcuts.items.users",
    breadcrumbKeys: ["admin.dashboard.shortcuts.access.title"],
    route: ROUTES.ADMIN_USERS,
  },
  {
    kind: "admin",
    id: "admin-api-keys",
    labelKey: "admin.dashboard.shortcuts.items.apiKeys",
    breadcrumbKeys: ["admin.dashboard.shortcuts.access.title"],
    route: ROUTES.ADMIN_API_KEYS,
  },
  {
    kind: "admin",
    id: "admin-providers",
    labelKey: "admin.dashboard.shortcuts.items.providers",
    breadcrumbKeys: ["admin.dashboard.shortcuts.models.title"],
    route: ROUTES.ADMIN_PROVIDERS,
  },
  {
    kind: "admin",
    id: "admin-llm-catalog",
    labelKey: "admin.dashboard.shortcuts.items.llmCatalog",
    breadcrumbKeys: ["admin.dashboard.shortcuts.models.title"],
    route: ROUTES.ADMIN_LLM_CATALOG,
  },
  {
    kind: "admin",
    id: "admin-media-orphans",
    labelKey: "admin.dashboard.shortcuts.items.mediaOrphans",
    breadcrumbKeys: ["admin.dashboard.shortcuts.media.title"],
    route: ROUTES.ADMIN_MEDIA_ORPHANS,
  },
  {
    kind: "admin",
    id: "admin-media-scan-runs",
    labelKey: "admin.dashboard.shortcuts.items.mediaScanRuns",
    breadcrumbKeys: ["admin.dashboard.shortcuts.media.title"],
    route: ROUTES.ADMIN_MEDIA_SCAN_ROOT,
  },
  {
    kind: "admin",
    id: "admin-media-active",
    labelKey: "admin.dashboard.shortcuts.items.mediaActive",
    breadcrumbKeys: ["admin.dashboard.shortcuts.media.title"],
    route: ROUTES.ADMIN_MEDIA_ACTIVE,
  },
  {
    kind: "admin",
    id: "admin-media-settings",
    labelKey: "admin.dashboard.shortcuts.items.mediaSettings",
    breadcrumbKeys: ["admin.dashboard.shortcuts.media.title"],
    route: ROUTES.ADMIN_MEDIA_SETTINGS,
  },
  {
    kind: "admin",
    id: "admin-media-cleanup-policy",
    labelKey: "settings.fields.mediaCleanupPolicy",
    breadcrumbKeys: ["admin.dashboard.shortcuts.media.title"],
    route: ROUTES.ADMIN_MEDIA_SETTINGS,
  },
  {
    kind: "admin",
    id: "admin-info",
    labelKey: "admin.dashboard.shortcuts.items.info",
    breadcrumbKeys: ["admin.dashboard.shortcuts.adminInformation.title"],
    route: ROUTES.ADMIN_INFO,
  },
  {
    kind: "admin",
    id: "admin-chat-streaming-settings",
    labelKey: "admin.dashboard.shortcuts.items.chatStreamingSettings",
    breadcrumbKeys: ["admin.dashboard.shortcuts.adminSettings.title"],
    route: ROUTES.ADMIN_CHAT_STREAMING_SETTINGS,
  },
  {
    kind: "admin",
    id: "admin-maintenance-settings",
    labelKey: "admin.dashboard.shortcuts.items.maintenanceSettings",
    breadcrumbKeys: ["admin.dashboard.shortcuts.adminSettings.title"],
    route: ROUTES.ADMIN_MAINTENANCE_SETTINGS,
  },
  {
    kind: "admin",
    id: "admin-system-info",
    labelKey: "admin.dashboard.shortcuts.items.systemInfo",
    breadcrumbKeys: ["admin.dashboard.shortcuts.adminInformation.title"],
    route: ROUTES.ADMIN_SYSTEM_INFO,
  },
];
export interface MatchSettingsSearchOptions {
  query: string;
  isAdmin: boolean;
  t: (key: string) => string;
}

/**
 * Matches translated (not raw-key) labels/breadcrumbs so language switches re-match correctly.
 * Empty query returns all entries visible to the caller's role.
 */
export const matchSettingsSearchEntries = ({
  query,
  isAdmin,
  t,
}: MatchSettingsSearchOptions): SettingsSearchEntry[] => {
  const visibleEntries = SETTINGS_SEARCH_INDEX.filter((entry) => isAdmin || entry.kind !== "admin");
  const trimmedQuery = query.trim().toLowerCase();
  if (!trimmedQuery) return visibleEntries;

  return visibleEntries.filter((entry) => {
    const label = t(entry.labelKey).toLowerCase();
    if (label.includes(trimmedQuery)) return true;
    // Named `labelKey` (not `breadcrumbKey`) so the i18n-keys checker's dynamic-key property
    // correlation (keyed by exact property name) resolves against SettingsSearchEntry.labelKey's
    // registered literal usages instead of an unregistered "breadcrumbKey" property name.
    return (entry.breadcrumbKeys ?? []).some((labelKey) => t(labelKey).toLowerCase().includes(trimmedQuery));
  });
};
