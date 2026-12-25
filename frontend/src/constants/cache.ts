import type {
  ExportJobId,
  MediaAssetId,
  ProviderId,
  SessionId,
  UserId,
  WorkflowId,
  WorkflowRunId,
} from "@/types/semantic-types.gen";

export const CACHE_KEYS = {
  AUTH_USER: ["auth", "user"] as const,
  USER_SETTINGS: ["user", "settings"] as const,
  USERS: "users",
  API_KEYS: "api-keys",
  API_KEY_SCOPES: "api-key-scopes",
  SYSTEM_SETTINGS: ["system", "settings"] as const,
  LLM_CATALOG_STATUS: ["system", "llm-catalog-status"] as const,
  MODELS: ["models"] as const,
  PROVIDERS: ["providers"] as const,
  PROVIDER_STATUS: (providerId: ProviderId) => ["providers", providerId, "status"] as const,
  PROVIDER_LLAMA_SWAP_CONFIG: (providerId: ProviderId) => ["providers", providerId, "llama-swap-config"] as const,
  CHAT_SESSIONS: ["chat", "sessions"] as const,
  EXPORT_ALL_SESSION_JOB: (jobId: ExportJobId) => ["chat", "export-all-sessions", jobId] as const,
  EXPORT_JOBS: (userId: UserId) => ["exports", userId] as const,
  CHAT_SESSION_META: (sessionId: SessionId) => ["chat", "session-meta", sessionId] as const,
  CHAT_SESSION_META_NONE: ["chat", "session-meta", "none"] as const,
  CHAT_SESSION_STATISTICS: (sessionId: SessionId, contentVersion: string) =>
    ["chat", "session-statistics", sessionId, contentVersion] as const,
  CHAT_HISTORY: (sessionId: SessionId) => ["chat", "history", sessionId] as const,
  WORKFLOW_PRESETS: ["workflow", "presets"] as const,
  WORKFLOW_EXECUTION_HISTORY_BASE: (sessionId: SessionId) => ["workflow", "execution-history", sessionId] as const,
  WORKFLOW_EXECUTION_HISTORY: (
    sessionId: SessionId,
    filters: {
      status?: string;
      workflowId?: WorkflowId;
      runId?: WorkflowRunId;
      limit?: number;
    } = {},
  ) => [...CACHE_KEYS.WORKFLOW_EXECUTION_HISTORY_BASE(sessionId), filters] as const,
  USER_MEDIA: ["user-media"] as const,
  MEDIA_REFERENCES: (mediaAssetId: MediaAssetId) => ["media-references", mediaAssetId] as const,
  ADMIN_MEDIA_ASSETS: ["admin-media", "assets"] as const,
  ADMIN_MEDIA_ORPHANS: ["admin-media", "orphans"] as const,
  ADMIN_MEDIA_SCAN_RUNS: ["admin-media", "scan-runs"] as const,
  AUTH_SESSIONS: ["auth", "sessions"] as const,
} as const;

export const DEFAULT_QUERY_CACHE_CONFIG = {
  staleTime: 5000,
  gcTime: 60000,
} as const;

export const CACHE_CONFIG = {
  AUTH: { staleTime: 300000, gcTime: 1800000 },
  CHAT: { staleTime: 1000, gcTime: 10000 },
  CONFIG: { staleTime: 30000, gcTime: 120000 },
  // Shared short-lived model resource; consumers invalidate it after lifecycle actions.
  MODELS: DEFAULT_QUERY_CACHE_CONFIG,
  // User settings are kept at the default cache lifetime and refreshed after saves.
  USER_SETTINGS: DEFAULT_QUERY_CACHE_CONFIG,
  // Mutations explicitly refetch the rarely changed keys and scopes.
  API_KEYS: { staleTime: 300000, gcTime: 1800000 },
  // Keep revocation and logout session counts fresh.
  AUTH_SESSIONS: DEFAULT_QUERY_CACHE_CONFIG,
} as const;

export const STORAGE_KEYS = {
  SIDEBAR_COLLAPSED: "sidebar_collapsed",
  SIDEBAR_EXPANDED_ITEMS: "sidebar_expanded_items",
  WORKFLOW_PANEL_OPEN: "workflow_panel_open",
  COMPOSER_TEXT_DRAFT: "composer_text_draft",
  SETUP_COMPLETED: "setup_completed",
} as const;

export type StorageKey = (typeof STORAGE_KEYS)[keyof typeof STORAGE_KEYS];

export type StorageScope = "application-scoped" | "device-scoped" | "user-scoped";
export type StorageLogoutBehavior = "keep" | "clear";
export type StorageTabSyncBehavior = "notify" | "silent";
export type StorageArea = "local" | "session";

export interface StorageKeyMetadata {
  area: StorageArea;
  scope: StorageScope;
  logoutBehavior: StorageLogoutBehavior;
  tabSyncBehavior: StorageTabSyncBehavior;
}

export const STORAGE_KEY_METADATA = {
  [STORAGE_KEYS.SIDEBAR_COLLAPSED]: {
    area: "local",
    scope: "application-scoped",
    logoutBehavior: "keep",
    tabSyncBehavior: "notify",
  },
  [STORAGE_KEYS.SIDEBAR_EXPANDED_ITEMS]: {
    area: "local",
    scope: "application-scoped",
    logoutBehavior: "keep",
    tabSyncBehavior: "notify",
  },
  [STORAGE_KEYS.WORKFLOW_PANEL_OPEN]: {
    area: "local",
    scope: "device-scoped",
    logoutBehavior: "keep",
    tabSyncBehavior: "silent",
  },
  [STORAGE_KEYS.COMPOSER_TEXT_DRAFT]: {
    area: "session",
    scope: "user-scoped",
    logoutBehavior: "clear",
    tabSyncBehavior: "silent",
  },
  [STORAGE_KEYS.SETUP_COMPLETED]: {
    area: "session",
    scope: "application-scoped",
    logoutBehavior: "keep",
    tabSyncBehavior: "silent",
  },
} as const satisfies Record<StorageKey, StorageKeyMetadata>;

export const SERVICE_STORAGE_KEYS = {
  CROSS_TAB_EVENT_SENTINEL: "app.crossTabEvent",
  CROSS_TAB_EVENT_TAB_ID: "app.crossTabEvents.tabId",
  REFRESH_LEASE_LOCK: "auth.refreshLeaseLock",
} as const;

export type ServiceStorageKey = (typeof SERVICE_STORAGE_KEYS)[keyof typeof SERVICE_STORAGE_KEYS];
export type ServiceStorageKind = "local" | "session";

export interface ServiceStorageKeyMetadata {
  storage: ServiceStorageKind;
}

export const SERVICE_STORAGE_KEY_METADATA = {
  [SERVICE_STORAGE_KEYS.CROSS_TAB_EVENT_SENTINEL]: { storage: "local" },
  [SERVICE_STORAGE_KEYS.CROSS_TAB_EVENT_TAB_ID]: { storage: "session" },
  [SERVICE_STORAGE_KEYS.REFRESH_LEASE_LOCK]: { storage: "local" },
} as const satisfies Record<ServiceStorageKey, ServiceStorageKeyMetadata>;

export const DOM_IDS = {
  ROOT: "root",
} as const;

export type CacheKey = (typeof CACHE_KEYS)[keyof typeof CACHE_KEYS];
