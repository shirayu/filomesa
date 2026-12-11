import { lazy } from "react";

export const LoginPage = lazy(() => import("@/pages/login").then((module) => ({ default: module.LoginPage })));
export const ChatPage = lazy(() => import("@/pages/chat").then((module) => ({ default: module.ChatPage })));
export const ChatHistoryPage = lazy(() =>
  import("@/pages/chat/history").then((module) => ({ default: module.ChatHistoryPage })),
);
export const ExportsPage = lazy(() => import("@/pages/exports").then((module) => ({ default: module.ExportsPage })));
export const ChatImportPage = lazy(() =>
  import("@/pages/chat-import").then((module) => ({ default: module.ChatImportPage })),
);
export const NotificationsPage = lazy(() =>
  import("@/pages/notifications").then((module) => ({ default: module.NotificationsPage })),
);
export const KeyboardShortcutsPage = lazy(() =>
  import("@/pages/keyboard-shortcuts").then((module) => ({ default: module.KeyboardShortcutsPage })),
);
export const LicensesPage = lazy(() =>
  import("@/pages/licenses/root").then((module) => ({ default: module.LicensesPage })),
);
export const AdminDashboardPage = lazy(() =>
  import("@/pages/admin/root").then((module) => ({ default: module.AdminDashboardPage })),
);
export const UsersPage = lazy(() => import("@/pages/admin/users").then((module) => ({ default: module.UsersPage })));
export const ApiKeysPage = lazy(() =>
  import("@/pages/admin/api-keys").then((module) => ({ default: module.ApiKeysPage })),
);
export const AdminLlmCatalogPage = lazy(() =>
  import("@/pages/admin/llm-catalog").then((module) => ({ default: module.AdminLlmCatalogPage })),
);
export const AdminMediaSettingsPage = lazy(() =>
  import("@/pages/admin/media/settings").then((module) => ({ default: module.AdminMediaSettingsPage })),
);
export const AdminExportSettingsPage = lazy(() =>
  import("@/pages/admin/media/export-settings").then((module) => ({ default: module.AdminExportSettingsPage })),
);
export const AdminChatStreamingSettingsPage = lazy(() =>
  import("@/pages/admin/chat-streaming-settings").then((module) => ({
    default: module.AdminChatStreamingSettingsPage,
  })),
);
export const AdminInfoPage = lazy(() =>
  import("@/pages/admin/info").then((module) => ({ default: module.AdminInfoPage })),
);
export const AdminMaintenanceSettingsPage = lazy(() =>
  import("@/pages/admin/maintenance-settings").then((module) => ({
    default: module.AdminMaintenanceSettingsPage,
  })),
);
export const AdminSystemInfoPage = lazy(() =>
  import("@/pages/admin/system-info").then((module) => ({ default: module.AdminSystemInfoPage })),
);
export const ProvidersPage = lazy(() =>
  import("@/pages/admin/providers").then((module) => ({ default: module.ProvidersPage })),
);
export const ProviderDetailsPage = lazy(() =>
  import("@/features/providers/components/ProviderDetailsPage").then((module) => ({
    default: module.ProviderDetailsPage,
  })),
);
export const AdminMediaRootPage = lazy(() =>
  import("@/pages/admin/media/root").then((module) => ({ default: module.AdminMediaRootPage })),
);
export const AdminMediaActivePage = lazy(() =>
  import("@/pages/admin/media/active").then((module) => ({ default: module.AdminMediaActivePage })),
);
export const AdminMediaOrphansPage = lazy(() =>
  import("@/pages/admin/media/orphans").then((module) => ({ default: module.AdminMediaOrphansPage })),
);
export const AdminMediaScanRunsPage = lazy(() =>
  import("@/pages/admin/media/scan/root").then((module) => ({ default: module.AdminMediaScanRunsPage })),
);
export const SettingsPage = lazy(() =>
  import("@/pages/settings/root").then((module) => ({ default: module.SettingsPage })),
);
export const SettingsProfilePage = lazy(() =>
  import("@/pages/settings/profile/root").then((module) => ({ default: module.SettingsProfilePage })),
);
export const SettingsPasswordPage = lazy(() =>
  import("@/pages/settings/password/root").then((module) => ({ default: module.SettingsPasswordPage })),
);
export const SettingsSessionsPage = lazy(() =>
  import("@/pages/settings/sessions/root").then((module) => ({ default: module.SettingsSessionsPage })),
);
export const SettingsDisplayPage = lazy(() =>
  import("@/pages/settings/display/root").then((module) => ({ default: module.SettingsDisplayPage })),
);
export const SettingsChatPage = lazy(() =>
  import("@/pages/settings/chat/root").then((module) => ({ default: module.SettingsChatPage })),
);
export const SettingsTitleGenerationPage = lazy(() =>
  import("@/pages/settings/title-generation/root").then((module) => ({ default: module.SettingsTitleGenerationPage })),
);
export const SettingsNotificationsPage = lazy(() =>
  import("@/pages/settings/notifications/root").then((module) => ({ default: module.SettingsNotificationsPage })),
);
export const SettingsMediaPage = lazy(() =>
  import("@/pages/settings/media/root").then((module) => ({ default: module.SettingsMediaPage })),
);
export const SettingsExportPage = lazy(() =>
  import("@/pages/settings/export/root").then((module) => ({ default: module.SettingsExportPage })),
);
export const SettingsImportPage = lazy(() =>
  import("@/pages/settings/import/root").then((module) => ({ default: module.SettingsImportPage })),
);
export const MyMediaPage = lazy(() => import("@/pages/media").then((module) => ({ default: module.MyMediaPage })));
export const ModelsPage = lazy(() => import("@/pages/models/root").then((module) => ({ default: module.ModelsPage })));
export const ModelLabelsPage = lazy(() =>
  import("@/pages/models/labels").then((module) => ({ default: module.ModelLabelsPage })),
);
export const ModelLabelGroupsPage = lazy(() =>
  import("@/pages/models/label-groups").then((module) => ({ default: module.ModelLabelGroupsPage })),
);
export const ModelCopyAnnotationsPage = lazy(() =>
  import("@/pages/models/annotations/root").then((module) => ({ default: module.ModelCopyAnnotationsPage })),
);
export const ModelOrphansAnnotationsPage = lazy(() =>
  import("@/pages/models/annotations/orphans").then((module) => ({ default: module.ModelOrphansAnnotationsPage })),
);
export const MainLayout = lazy(() =>
  import("@/components/layout/MainLayout").then((module) => ({ default: module.MainLayout })),
);
export const Toaster = lazy(() => import("@/components/ui/sonner").then((module) => ({ default: module.Toaster })));
