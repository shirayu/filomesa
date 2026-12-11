import { type ReactNode, Suspense } from "react";
import { Navigate } from "react-router";
import { ApplicationLayoutComposition, PublicApplicationLayoutComposition } from "@/application-layout-composition";
import type {
  ApplicationRouteDefinition,
  ApplicationRouteDynamicPattern,
  ApplicationRouteId,
  ApplicationRouteKind,
} from "@/application-route-contract";
import { MainLayoutLoading, RoutePageLoading } from "@/components/layout/RouteLoadingStates";
import { ROUTES } from "@/constants/routes.gen";
import { AdminRoute } from "@/features/auth/components/AdminRoute";
import { ProtectedRoute } from "@/features/auth/components/ProtectedRoute";
import {
  AdminChatStreamingSettingsPage,
  AdminDashboardPage,
  AdminExportSettingsPage,
  AdminInfoPage,
  AdminLlmCatalogPage,
  AdminMaintenanceSettingsPage,
  AdminMediaActivePage,
  AdminMediaOrphansPage,
  AdminMediaRootPage,
  AdminMediaScanRunsPage,
  AdminMediaSettingsPage,
  AdminSystemInfoPage,
  ApiKeysPage,
  ChatHistoryPage,
  ChatImportPage,
  ChatPage,
  ExportsPage,
  KeyboardShortcutsPage,
  LicensesPage,
  LoginPage,
  MainLayout,
  ModelCopyAnnotationsPage,
  ModelLabelGroupsPage,
  ModelLabelsPage,
  ModelOrphansAnnotationsPage,
  ModelsPage,
  MyMediaPage,
  NotificationsPage,
  ProviderDetailsPage,
  ProvidersPage,
  SettingsChatPage,
  SettingsDisplayPage,
  SettingsExportPage,
  SettingsImportPage,
  SettingsMediaPage,
  SettingsNotificationsPage,
  SettingsPage,
  SettingsPasswordPage,
  SettingsProfilePage,
  SettingsSessionsPage,
  SettingsTitleGenerationPage,
  UsersPage,
} from "@/lazyPages";

const publicRoute = (id: ApplicationRouteId, path: string, element: ReactNode): ApplicationRouteDefinition => ({
  id,
  path,
  access: "public",
  shell: "none",
  dynamic: "static",
  kind: "page",
  element,
});

const publicShellRoute = (id: ApplicationRouteId, path: string, element: ReactNode): ApplicationRouteDefinition => ({
  id,
  path,
  access: "public",
  shell: "main",
  dynamic: "static",
  kind: "page",
  element,
});

const publicRedirect = (id: ApplicationRouteId, path: string, to: string): ApplicationRouteDefinition => ({
  id,
  path,
  access: "public",
  shell: "none",
  dynamic: "static",
  kind: "redirect",
  element: <Navigate to={to} replace />,
});

const protectedRoute = (
  id: ApplicationRouteId,
  path: string,
  element: ReactNode,
  dynamic: ApplicationRouteDynamicPattern = "static",
): ApplicationRouteDefinition => ({
  id,
  path,
  access: "authenticated",
  shell: "main",
  dynamic,
  kind: "page",
  element,
});

const protectedRedirect = (id: ApplicationRouteId, path: string, to: string): ApplicationRouteDefinition => ({
  id,
  path,
  access: "authenticated",
  shell: "main",
  dynamic: "static",
  kind: "redirect",
  element: <Navigate to={to} replace />,
});

const adminRoute = (
  id: ApplicationRouteId,
  path: string,
  element: ReactNode,
  kind: ApplicationRouteKind = "page",
): ApplicationRouteDefinition => ({
  id,
  path,
  access: "admin",
  shell: "main",
  dynamic: "static",
  kind,
  element,
});

export const APPLICATION_ROUTE_COMPOSITION = [
  publicRoute("LOGIN", ROUTES.LOGIN, <LoginPage />),
  publicShellRoute("LICENSES", ROUTES.LICENSES, <LicensesPage />),
  publicRedirect("ROOT", ROUTES.ROOT, ROUTES.CHAT),
  protectedRoute("CHAT_HISTORY", ROUTES.CHAT_HISTORY, <ChatHistoryPage />),
  protectedRoute("EXPORTS", ROUTES.EXPORTS, <ExportsPage />),
  protectedRoute("CHAT_IMPORT", ROUTES.CHAT_IMPORT, <ChatImportPage />),
  protectedRoute("NOTIFICATIONS", ROUTES.NOTIFICATIONS, <NotificationsPage />),
  protectedRoute("KEYBOARD_SHORTCUTS", ROUTES.KEYBOARD_SHORTCUTS, <KeyboardShortcutsPage />),
  protectedRoute("CHAT", ROUTES.CHAT, <ChatPage />),
  protectedRoute("CHAT_SESSION", `${ROUTES.CHAT}/:id`, <ChatPage />, "chat-session"),
  protectedRoute("SETTINGS_ROOT", ROUTES.SETTINGS_ROOT, <SettingsPage />),
  protectedRoute("SETTINGS_PROFILE_ROOT", ROUTES.SETTINGS_PROFILE_ROOT, <SettingsProfilePage />),
  protectedRoute("SETTINGS_PASSWORD_ROOT", ROUTES.SETTINGS_PASSWORD_ROOT, <SettingsPasswordPage />),
  protectedRoute("SETTINGS_SESSIONS_ROOT", ROUTES.SETTINGS_SESSIONS_ROOT, <SettingsSessionsPage />),
  protectedRoute("SETTINGS_DISPLAY_ROOT", ROUTES.SETTINGS_DISPLAY_ROOT, <SettingsDisplayPage />),
  protectedRoute("SETTINGS_CHAT_ROOT", ROUTES.SETTINGS_CHAT_ROOT, <SettingsChatPage />),
  protectedRoute(
    "SETTINGS_TITLE_GENERATION_ROOT",
    ROUTES.SETTINGS_TITLE_GENERATION_ROOT,
    <SettingsTitleGenerationPage />,
  ),
  protectedRedirect("SETTINGS_ATTACHMENTS_ROOT", ROUTES.SETTINGS_ATTACHMENTS_ROOT, ROUTES.SETTINGS_MEDIA_ROOT),
  protectedRoute("SETTINGS_NOTIFICATIONS_ROOT", ROUTES.SETTINGS_NOTIFICATIONS_ROOT, <SettingsNotificationsPage />),
  protectedRoute("SETTINGS_MEDIA_ROOT", ROUTES.SETTINGS_MEDIA_ROOT, <SettingsMediaPage />),
  protectedRoute("SETTINGS_EXPORT_ROOT", ROUTES.SETTINGS_EXPORT_ROOT, <SettingsExportPage />),
  protectedRoute("SETTINGS_IMPORT_ROOT", ROUTES.SETTINGS_IMPORT_ROOT, <SettingsImportPage />),
  protectedRoute("MEDIA", ROUTES.MEDIA, <MyMediaPage />),
  protectedRoute("PROVIDER_DETAILS", ROUTES.PROVIDER_DETAILS, <ProviderDetailsPage />, "provider-detail"),
  protectedRoute("MODELS_ROOT", ROUTES.MODELS_ROOT, <ModelsPage />),
  protectedRoute("MODELS_LABELS", ROUTES.MODELS_LABELS, <ModelLabelsPage />),
  protectedRoute("MODELS_LABEL_GROUPS", ROUTES.MODELS_LABEL_GROUPS, <ModelLabelGroupsPage />),
  protectedRoute("MODELS_ANNOTATIONS_ROOT", ROUTES.MODELS_ANNOTATIONS_ROOT, <ModelCopyAnnotationsPage />),
  protectedRoute("MODELS_ANNOTATIONS_ORPHANS", ROUTES.MODELS_ANNOTATIONS_ORPHANS, <ModelOrphansAnnotationsPage />),
  adminRoute("ADMIN_ROOT", ROUTES.ADMIN_ROOT, <AdminDashboardPage />),
  adminRoute("ADMIN_USERS", ROUTES.ADMIN_USERS, <UsersPage />),
  adminRoute("ADMIN_API_KEYS", ROUTES.ADMIN_API_KEYS, <ApiKeysPage />),
  adminRoute("ADMIN_LLM_CATALOG", ROUTES.ADMIN_LLM_CATALOG, <AdminLlmCatalogPage />),
  adminRoute("ADMIN_MEDIA_SETTINGS", ROUTES.ADMIN_MEDIA_SETTINGS, <AdminMediaSettingsPage />),
  adminRoute("ADMIN_MEDIA_EXPORT_SETTINGS", ROUTES.ADMIN_MEDIA_EXPORT_SETTINGS, <AdminExportSettingsPage />),
  adminRoute("ADMIN_INFO", ROUTES.ADMIN_INFO, <AdminInfoPage />),
  adminRoute("ADMIN_CHAT_STREAMING_SETTINGS", ROUTES.ADMIN_CHAT_STREAMING_SETTINGS, <AdminChatStreamingSettingsPage />),
  adminRoute("ADMIN_MAINTENANCE_SETTINGS", ROUTES.ADMIN_MAINTENANCE_SETTINGS, <AdminMaintenanceSettingsPage />),
  adminRoute("ADMIN_SYSTEM_INFO", ROUTES.ADMIN_SYSTEM_INFO, <AdminSystemInfoPage />),
  adminRoute("ADMIN_PROVIDERS", ROUTES.ADMIN_PROVIDERS, <ProvidersPage />),
  adminRoute("ADMIN_MEDIA_ROOT", ROUTES.ADMIN_MEDIA_ROOT, <AdminMediaRootPage />, "redirect"),
  adminRoute("ADMIN_MEDIA_ACTIVE", ROUTES.ADMIN_MEDIA_ACTIVE, <AdminMediaActivePage />),
  adminRoute("ADMIN_MEDIA_ORPHANS", ROUTES.ADMIN_MEDIA_ORPHANS, <AdminMediaOrphansPage />),
  adminRoute("ADMIN_MEDIA_SCAN_ROOT", ROUTES.ADMIN_MEDIA_SCAN_ROOT, <AdminMediaScanRunsPage />),
] as const satisfies readonly ApplicationRouteDefinition[];

const withShell = (route: ApplicationRouteDefinition): ReactNode => {
  if (route.shell === "none") {
    return route.element;
  }

  return (
    <Suspense fallback={<MainLayoutLoading />}>
      <MainLayout
        composition={route.access === "public" ? PublicApplicationLayoutComposition : ApplicationLayoutComposition}
      >
        <Suspense fallback={<RoutePageLoading />}>{route.element}</Suspense>
      </MainLayout>
    </Suspense>
  );
};

export const renderApplicationRoute = (route: ApplicationRouteDefinition): ReactNode => {
  const element = withShell(route);

  if (route.access === "public") {
    return element;
  }
  if (route.access === "authenticated") {
    return <ProtectedRoute>{element}</ProtectedRoute>;
  }
  return <AdminRoute>{element}</AdminRoute>;
};
