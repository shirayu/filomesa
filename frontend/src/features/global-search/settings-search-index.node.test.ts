import { describe, expect, it } from "vitest";
import { ROUTES } from "@/constants/routes.gen";
import i18n from "@/lib/i18n";
import { matchSettingsSearchEntries, SETTINGS_SEARCH_INDEX } from "./settings-search-index";

/**
 * Independently hand-written oracle for the production settings search index. This is not
 * derived by re-importing/re-deriving from SETTINGS_SEARCH_INDEX or from route-meta.ts; it is
 * a fixture of what the index is expected to contain, compared bidirectionally (both "missing
 * from production" and "unexpected in production") so drift in either file is caught.
 */
const EXPECTED_ENTRIES: Array<{ id: string; kind: "setting" | "admin"; labelKey: string; route: string }> = [
  {
    id: "settings-timezone",
    kind: "setting",
    labelKey: "userSettings.fields.timezone",
    route: ROUTES.SETTINGS_DISPLAY_ROOT,
  },
  {
    id: "settings-title-generation-model-enabled",
    kind: "setting",
    labelKey: "userSettings.fields.titleGenerationModelEnabled",
    route: ROUTES.SETTINGS_TITLE_GENERATION_ROOT,
  },
  {
    id: "settings-title-generation-model",
    kind: "setting",
    labelKey: "userSettings.fields.titleGenerationModel",
    route: ROUTES.SETTINGS_TITLE_GENERATION_ROOT,
  },
  {
    id: "settings-auto-title-generation-enabled",
    kind: "setting",
    labelKey: "userSettings.fields.autoTitleGenerationEnabled",
    route: ROUTES.SETTINGS_TITLE_GENERATION_ROOT,
  },
  {
    id: "settings-auto-title-generation-prompt",
    kind: "setting",
    labelKey: "userSettings.fields.autoTitleGenerationPrompt",
    route: ROUTES.SETTINGS_TITLE_GENERATION_ROOT,
  },
  {
    id: "settings-show-generation-time",
    kind: "setting",
    labelKey: "userSettings.fields.showGenerationTime",
    route: ROUTES.SETTINGS_CHAT_ROOT,
  },
  {
    id: "settings-show-session-message-count",
    kind: "setting",
    labelKey: "userSettings.fields.showSessionMessageCount",
    route: ROUTES.SETTINGS_CHAT_ROOT,
  },
  {
    id: "settings-show-session-preview",
    kind: "setting",
    labelKey: "userSettings.fields.showSessionPreview",
    route: ROUTES.SETTINGS_CHAT_ROOT,
  },
  {
    id: "settings-composer-text-draft-persistence-enabled",
    kind: "setting",
    labelKey: "userSettings.fields.composerTextDraftPersistenceEnabled",
    route: ROUTES.SETTINGS_CHAT_ROOT,
  },
  {
    id: "settings-reasoning-effort-default",
    kind: "setting",
    labelKey: "userSettings.fields.reasoningEffortDefault",
    route: ROUTES.SETTINGS_CHAT_ROOT,
  },
  {
    id: "settings-client-image-resize-enabled",
    kind: "setting",
    labelKey: "userSettings.fields.clientImageResizeEnabled",
    route: ROUTES.SETTINGS_MEDIA_ROOT,
  },
  {
    id: "settings-long-text-paste-auto-attach-enabled",
    kind: "setting",
    labelKey: "userSettings.fields.longTextPasteAutoAttachEnabled",
    route: ROUTES.SETTINGS_MEDIA_ROOT,
  },
  {
    id: "settings-long-text-paste-auto-attach-threshold-bytes",
    kind: "setting",
    labelKey: "userSettings.fields.longTextPasteAutoAttachThresholdBytes",
    route: ROUTES.SETTINGS_MEDIA_ROOT,
  },
  {
    id: "settings-media-cleanup-policy",
    kind: "setting",
    labelKey: "userSettings.fields.mediaCleanupPolicy",
    route: ROUTES.SETTINGS_MEDIA_ROOT,
  },
  {
    id: "settings-notification-toast-display",
    kind: "setting",
    labelKey: "userSettings.fields.notificationToastDisplay",
    route: ROUTES.SETTINGS_NOTIFICATIONS_ROOT,
  },
  {
    id: "settings-show-success-toasts",
    kind: "setting",
    labelKey: "userSettings.fields.showSuccessToasts",
    route: ROUTES.SETTINGS_NOTIFICATIONS_ROOT,
  },
  {
    id: "settings-notification-history-storage",
    kind: "setting",
    labelKey: "userSettings.fields.notificationHistoryStorage",
    route: ROUTES.SETTINGS_NOTIFICATIONS_ROOT,
  },
  {
    id: "settings-record-success-history",
    kind: "setting",
    labelKey: "userSettings.fields.recordSuccessHistory",
    route: ROUTES.SETTINGS_NOTIFICATIONS_ROOT,
  },
  {
    id: "settings-workflow-notifications-enabled",
    kind: "setting",
    labelKey: "userSettings.fields.workflowNotificationsEnabled",
    route: ROUTES.SETTINGS_NOTIFICATIONS_ROOT,
  },
  { id: "admin-users", kind: "admin", labelKey: "admin.dashboard.shortcuts.items.users", route: ROUTES.ADMIN_USERS },
  {
    id: "admin-api-keys",
    kind: "admin",
    labelKey: "admin.dashboard.shortcuts.items.apiKeys",
    route: ROUTES.ADMIN_API_KEYS,
  },
  {
    id: "admin-providers",
    kind: "admin",
    labelKey: "admin.dashboard.shortcuts.items.providers",
    route: ROUTES.ADMIN_PROVIDERS,
  },
  {
    id: "admin-llm-catalog",
    kind: "admin",
    labelKey: "admin.dashboard.shortcuts.items.llmCatalog",
    route: ROUTES.ADMIN_LLM_CATALOG,
  },
  {
    id: "admin-media-orphans",
    kind: "admin",
    labelKey: "admin.dashboard.shortcuts.items.mediaOrphans",
    route: ROUTES.ADMIN_MEDIA_ORPHANS,
  },
  {
    id: "admin-media-scan-runs",
    kind: "admin",
    labelKey: "admin.dashboard.shortcuts.items.mediaScanRuns",
    route: ROUTES.ADMIN_MEDIA_SCAN_ROOT,
  },
  {
    id: "admin-media-active",
    kind: "admin",
    labelKey: "admin.dashboard.shortcuts.items.mediaActive",
    route: ROUTES.ADMIN_MEDIA_ACTIVE,
  },
  {
    id: "admin-media-settings",
    kind: "admin",
    labelKey: "admin.dashboard.shortcuts.items.mediaSettings",
    route: ROUTES.ADMIN_MEDIA_SETTINGS,
  },
  {
    id: "admin-media-cleanup-policy",
    kind: "admin",
    labelKey: "settings.fields.mediaCleanupPolicy",
    route: ROUTES.ADMIN_MEDIA_SETTINGS,
  },
  { id: "admin-info", kind: "admin", labelKey: "admin.dashboard.shortcuts.items.info", route: ROUTES.ADMIN_INFO },
  {
    id: "admin-chat-streaming-settings",
    kind: "admin",
    labelKey: "admin.dashboard.shortcuts.items.chatStreamingSettings",
    route: ROUTES.ADMIN_CHAT_STREAMING_SETTINGS,
  },
  {
    id: "admin-maintenance-settings",
    kind: "admin",
    labelKey: "admin.dashboard.shortcuts.items.maintenanceSettings",
    route: ROUTES.ADMIN_MAINTENANCE_SETTINGS,
  },
  {
    id: "admin-system-info",
    kind: "admin",
    labelKey: "admin.dashboard.shortcuts.items.systemInfo",
    route: ROUTES.ADMIN_SYSTEM_INFO,
  },
];

const EXPECTED_SETTINGS_INFORMATION_ENTRIES: Record<string, { labelKey: string; breadcrumbKeys: string[] }> = {
  "admin-maintenance-settings": {
    labelKey: "admin.dashboard.shortcuts.items.maintenanceSettings",
    breadcrumbKeys: ["admin.dashboard.shortcuts.adminSettings.title"],
  },
  "admin-chat-streaming-settings": {
    labelKey: "admin.dashboard.shortcuts.items.chatStreamingSettings",
    breadcrumbKeys: ["admin.dashboard.shortcuts.adminSettings.title"],
  },
  "admin-info": {
    labelKey: "admin.dashboard.shortcuts.items.info",
    breadcrumbKeys: ["admin.dashboard.shortcuts.adminInformation.title"],
  },
  "admin-system-info": {
    labelKey: "admin.dashboard.shortcuts.items.systemInfo",
    breadcrumbKeys: ["admin.dashboard.shortcuts.adminInformation.title"],
  },
};

const toKey = (entry: { id: string; kind: string; labelKey: string; route: string }) =>
  `${entry.id}|${entry.kind}|${entry.labelKey}|${entry.route}`;

describe("SETTINGS_SEARCH_INDEX", () => {
  it("matches the independent inventory fixture bidirectionally", () => {
    const productionKeys = new Set(SETTINGS_SEARCH_INDEX.map(toKey));
    const expectedKeys = new Set(EXPECTED_ENTRIES.map(toKey));

    const missingFromProduction = [...expectedKeys].filter((key) => !productionKeys.has(key));
    const unexpectedInProduction = [...productionKeys].filter((key) => !expectedKeys.has(key));

    expect(missingFromProduction).toEqual([]);
    expect(unexpectedInProduction).toEqual([]);
  });

  it("places Settings and Information admin entries under their dashboard group breadcrumbs", () => {
    for (const [id, expected] of Object.entries(EXPECTED_SETTINGS_INFORMATION_ENTRIES)) {
      const entry = SETTINGS_SEARCH_INDEX.find((candidate) => candidate.id === id);
      expect({ labelKey: entry?.labelKey, breadcrumbKeys: entry?.breadcrumbKeys }).toEqual(expected);
    }
  });

  it("exposes one System Information entry and no legacy status/version entries", () => {
    const ids = SETTINGS_SEARCH_INDEX.map((entry) => entry.id);
    expect(ids).toContain("admin-system-info");
    expect(ids).not.toContain("admin-system-status");
    expect(ids).not.toContain("admin-version");
    expect(SETTINGS_SEARCH_INDEX.find((entry) => entry.id === "admin-system-info")?.route).toBe(
      ROUTES.ADMIN_SYSTEM_INFO,
    );
  });

  it("requires every entry to declare a kind (discriminated union has no default)", () => {
    for (const entry of SETTINGS_SEARCH_INDEX) {
      expect(["setting", "admin"]).toContain(entry.kind);
    }
  });
});

describe("matchSettingsSearchEntries", () => {
  const t = (key: string) => i18n.getFixedT("en")(key);

  it("returns all entries for an empty query when the caller is admin", () => {
    const entries = matchSettingsSearchEntries({ query: "", isAdmin: true, t });
    expect(entries).toHaveLength(SETTINGS_SEARCH_INDEX.length);
  });

  it("excludes admin-kind entries for an empty query when the caller is not admin", () => {
    const entries = matchSettingsSearchEntries({ query: "", isAdmin: false, t });
    expect(entries.length).toBeGreaterThan(0);
    expect(entries.every((entry) => entry.kind !== "admin")).toBe(true);
  });

  it("matches translated labels case-insensitively", () => {
    const entries = matchSettingsSearchEntries({ query: "TIME DISPLAY", isAdmin: true, t });
    expect(entries.some((entry) => entry.id === "settings-timezone")).toBe(true);
  });

  it("matches on translated breadcrumb text", () => {
    const entries = matchSettingsSearchEntries({ query: "title generation", isAdmin: true, t });
    expect(entries.some((entry) => entry.id === "settings-auto-title-generation-enabled")).toBe(true);
  });

  it("does not return admin entries to a non-admin caller even when the query matches", () => {
    const entries = matchSettingsSearchEntries({ query: "users", isAdmin: false, t });
    expect(entries.some((entry) => entry.id === "admin-users")).toBe(false);
  });
});
