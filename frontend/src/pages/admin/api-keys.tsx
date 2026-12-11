import { Plus } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { PageSection, PageState } from "@/components/layout/body";
import { getAdminDashboardBackLink, ListPageTemplate, PageTemplateSection } from "@/components/layout/page-templates";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { DeleteTriggerButton } from "@/components/ui/delete-trigger-button";
import { StickyTableHeader, Table, TableBody, TableCell, TableHead, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { getRouteDisplayIcon, getRouteDisplayTone } from "@/constants/route-meta";
import { ROUTES } from "@/constants/routes.gen";
import { CreateApiKeyDialog } from "@/features/api-keys/components/CreateApiKeyDialog";
import { DeactivateApiKeyDialog } from "@/features/api-keys/components/DeactivateApiKeyDialog";
import { useAllApiKeys, useApiKeys } from "@/hooks/api/useApiKeys";
import { useAuth } from "@/hooks/auth/useAuth";
import { usePageTitle } from "@/hooks/usePageTitle";
import { useDateTime } from "@/lib/datetime";
import type { ApiKeyInfo } from "@/types/api/types.gen";

type ApiKey = ApiKeyInfo;

export const ApiKeysPage = () => {
  const { t } = useTranslation();
  usePageTitle(t("navigation.apiKeys"));
  const { user } = useAuth();
  const { formatDisplay } = useDateTime();
  const [createDialogOpen, setCreateDialogOpen] = useState(false);
  const [deactivateDialogOpen, setDeactivateDialogOpen] = useState(false);
  const [selectedApiKey, setSelectedApiKey] = useState<ApiKey | null>(null);
  const tone = getRouteDisplayTone(ROUTES.ADMIN_API_KEYS);
  const ApiKeysIcon = getRouteDisplayIcon(ROUTES.ADMIN_API_KEYS);
  const backLink = getAdminDashboardBackLink(t("admin.dashboard.back"));
  const header = {
    title: t("navigation.apiKeys"),
    icon: ApiKeysIcon,
    iconClassName: tone.icon,
    iconSurfaceClassName: tone.surface,
  };

  // Check if user is admin
  const isAdmin = user?.role === "admin";

  // Use appropriate hook based on user role
  const { data: userApiKeysData, isLoading: isLoadingUser, error: errorUser, refetch: refetchUser } = useApiKeys();
  const { data: allApiKeysData, isLoading: isLoadingAll, error: errorAll, refetch: refetchAll } = useAllApiKeys();

  // Use admin data if user is admin, otherwise use user data
  const apiKeysData = isAdmin ? allApiKeysData : userApiKeysData;
  const isLoading = isAdmin ? isLoadingAll : isLoadingUser;
  const error = isAdmin ? errorAll : errorUser;
  const refetch = isAdmin ? refetchAll : refetchUser;

  const handleDeactivate = (apiKey: ApiKey) => {
    setSelectedApiKey(apiKey);
    setDeactivateDialogOpen(true);
  };

  const handleSuccess = () => {
    refetch();
    setCreateDialogOpen(false);
    setDeactivateDialogOpen(false);
    setSelectedApiKey(null);
  };

  const getStatusBadgeVariant = (isActive: boolean, expiresAt: string | null) => {
    if (!isActive) return "outline";
    if (expiresAt && new Date(expiresAt) < new Date()) return "destructive";
    return "default";
  };

  const getStatusText = (isActive: boolean, expiresAt: string | null) => {
    if (!isActive) return t("apiKeys.status.inactive");
    if (expiresAt && new Date(expiresAt) < new Date()) return t("apiKeys.status.expired");
    return t("apiKeys.status.active");
  };

  const getCreatorDisplay = (apiKey: ApiKey) => {
    if (apiKey.created_by_username) {
      return `${apiKey.created_by_username} (${apiKey.created_by})`;
    }
    return `${apiKey.created_by}`;
  };

  if (isLoading) {
    return (
      <ListPageTemplate backLink={backLink} header={header}>
        <PageTemplateSection>
          <PageState variant="loading">{t("common.states.loading")}</PageState>
        </PageTemplateSection>
      </ListPageTemplate>
    );
  }

  if (error) {
    return (
      <ListPageTemplate backLink={backLink} header={header}>
        <PageTemplateSection>
          <PageState variant="error">{t("apiKeys.messages.loadError")}</PageState>
        </PageTemplateSection>
      </ListPageTemplate>
    );
  }

  const apiKeys = apiKeysData?.api_keys || [];
  const activeApiKeys = apiKeys.filter(
    (key) => key.is_active && (!key.expires_at || new Date(key.expires_at) >= new Date()),
  );
  const inactiveApiKeys = apiKeys.filter(
    (key) => !key.is_active || (key.expires_at && new Date(key.expires_at) < new Date()),
  );

  const renderApiKeysTable = (keys: ApiKey[], isActiveTab: boolean) =>
    keys.length === 0 ? (
      <div data-testid="api-keys-empty-state">
        <PageState variant="empty">
          <ApiKeysIcon className={`h-12 w-12 mx-auto mb-4 ${tone.icon}`} />
          <p className="text-muted-foreground">{t("apiKeys.messages.noKeys")}</p>
        </PageState>
      </div>
    ) : (
      <Table data-testid="api-keys-table" responsiveMode="adaptive" stickyHeader>
        <StickyTableHeader>
          <TableRow>
            <TableHead className="break-words">ID</TableHead>
            <TableHead>{t("apiKeys.columns.name")}</TableHead>
            <TableHead className="hidden md:table-cell">{t("apiKeys.columns.scope")}</TableHead>
            <TableHead>{t("apiKeys.columns.status")}</TableHead>
            <TableHead className="hidden lg:table-cell">{t("apiKeys.columns.lastUsed")}</TableHead>
            <TableHead className="hidden lg:table-cell">{t("apiKeys.columns.expiresAt")}</TableHead>
            <TableHead className="hidden xl:table-cell">{t("apiKeys.columns.createdAt")}</TableHead>
            <TableHead className="hidden xl:table-cell">{t("apiKeys.columns.createdBy")}</TableHead>
            <TableHead className="text-right">{t("apiKeys.columns.actions")}</TableHead>
          </TableRow>
        </StickyTableHeader>
        <TableBody>
          {keys.map((apiKey) => (
            <TableRow key={apiKey.id}>
              <TableCell className="break-all text-muted-foreground text-sm">{apiKey.id}</TableCell>
              <TableCell className="break-words font-medium">{apiKey.name}</TableCell>
              <TableCell className="hidden md:table-cell">
                <Badge variant="secondary">{apiKey.scope}</Badge>
              </TableCell>
              <TableCell>
                <Badge variant={getStatusBadgeVariant(apiKey.is_active, apiKey.expires_at)}>
                  {getStatusText(apiKey.is_active, apiKey.expires_at)}
                </Badge>
              </TableCell>
              <TableCell className="hidden lg:table-cell">
                {apiKey.last_used_at ? formatDisplay(apiKey.last_used_at) : t("apiKeys.messages.neverUsed")}
              </TableCell>
              <TableCell className="hidden lg:table-cell">
                {apiKey.expires_at ? formatDisplay(apiKey.expires_at) : "—"}
              </TableCell>
              <TableCell className="hidden xl:table-cell">{formatDisplay(apiKey.created_at)}</TableCell>
              <TableCell className="hidden break-all xl:table-cell">{getCreatorDisplay(apiKey)}</TableCell>
              <TableCell className="whitespace-nowrap text-right">
                {isActiveTab && (
                  <DeleteTriggerButton
                    size="icon-sm"
                    onClick={() => handleDeactivate(apiKey)}
                    aria-label={t("apiKeys.deactivate.title")}
                    title={t("apiKeys.deactivate.title")}
                    data-testid="api-key-deactivate-button"
                  />
                )}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    );

  return (
    <ListPageTemplate
      backLink={backLink}
      header={header}
      actions={
        <Button onClick={() => setCreateDialogOpen(true)} data-testid="api-keys-create-button">
          <Plus className="h-4 w-4 mr-2" />
          {t("apiKeys.actions.create")}
        </Button>
      }
    >
      <PageTemplateSection>
        <PageSection>
          <Tabs defaultValue="active" className="w-full">
            <TabsList className="w-full">
              <TabsTrigger value="active">
                {t("apiKeys.tabs.active")} ({activeApiKeys.length})
              </TabsTrigger>
              <TabsTrigger value="inactive">
                {t("apiKeys.tabs.inactive")} ({inactiveApiKeys.length})
              </TabsTrigger>
            </TabsList>
            <TabsContent value="active" className="mt-6">
              {renderApiKeysTable(activeApiKeys, true)}
            </TabsContent>
            <TabsContent value="inactive" className="mt-6">
              {renderApiKeysTable(inactiveApiKeys, false)}
            </TabsContent>
          </Tabs>
        </PageSection>
      </PageTemplateSection>

      <CreateApiKeyDialog open={createDialogOpen} onOpenChange={setCreateDialogOpen} onSuccess={handleSuccess} />

      <DeactivateApiKeyDialog
        open={deactivateDialogOpen}
        onOpenChange={setDeactivateDialogOpen}
        apiKey={selectedApiKey}
        onSuccess={handleSuccess}
      />
    </ListPageTemplate>
  );
};
