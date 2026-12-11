import type { ReactNode } from "react";

export type ApplicationRouteAccess = "public" | "authenticated" | "admin";
export type ApplicationRouteShell = "none" | "main";
export type ApplicationRouteKind = "page" | "redirect";
export type ApplicationRouteDynamicPattern = "static" | "chat-session" | "provider-detail";

export type ApplicationRouteId =
  | "LOGIN"
  | "ROOT"
  | "CHAT_HISTORY"
  | "CHAT_IMPORT"
  | "EXPORTS"
  | "NOTIFICATIONS"
  | "KEYBOARD_SHORTCUTS"
  | "LICENSES"
  | "CHAT"
  | "CHAT_SESSION"
  | "SETTINGS_ROOT"
  | "SETTINGS_PROFILE_ROOT"
  | "SETTINGS_PASSWORD_ROOT"
  | "SETTINGS_SESSIONS_ROOT"
  | "SETTINGS_DISPLAY_ROOT"
  | "SETTINGS_CHAT_ROOT"
  | "SETTINGS_TITLE_GENERATION_ROOT"
  | "SETTINGS_ATTACHMENTS_ROOT"
  | "SETTINGS_NOTIFICATIONS_ROOT"
  | "SETTINGS_MEDIA_ROOT"
  | "SETTINGS_EXPORT_ROOT"
  | "SETTINGS_IMPORT_ROOT"
  | "MEDIA"
  | "PROVIDER_DETAILS"
  | "MODELS_ROOT"
  | "MODELS_LABELS"
  | "MODELS_LABEL_GROUPS"
  | "MODELS_ANNOTATIONS_ROOT"
  | "MODELS_ANNOTATIONS_ORPHANS"
  | "ADMIN_ROOT"
  | "ADMIN_USERS"
  | "ADMIN_API_KEYS"
  | "ADMIN_LLM_CATALOG"
  | "ADMIN_MEDIA_SETTINGS"
  | "ADMIN_MEDIA_EXPORT_SETTINGS"
  | "ADMIN_INFO"
  | "ADMIN_MAINTENANCE_SETTINGS"
  | "ADMIN_CHAT_STREAMING_SETTINGS"
  | "ADMIN_SYSTEM_INFO"
  | "ADMIN_PROVIDERS"
  | "ADMIN_MEDIA_ROOT"
  | "ADMIN_MEDIA_ACTIVE"
  | "ADMIN_MEDIA_ORPHANS"
  | "ADMIN_MEDIA_SCAN_ROOT";

export interface ApplicationRouteDefinition {
  id: ApplicationRouteId;
  path: string;
  access: ApplicationRouteAccess;
  shell: ApplicationRouteShell;
  dynamic: ApplicationRouteDynamicPattern;
  kind: ApplicationRouteKind;
  element: ReactNode;
}
