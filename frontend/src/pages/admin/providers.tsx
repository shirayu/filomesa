import { Plus } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router";
import { PageSection, PageState, TableStateRow } from "@/components/layout/body";
import { getAdminDashboardBackLink, ListPageTemplate, PageTemplateSection } from "@/components/layout/page-templates";
import { Button } from "@/components/ui/button";
import { StickyTableHeader, Table, TableBody, TableHead, TableRow } from "@/components/ui/table";
import { getProviderDetailsPath, type ProviderDetailsNavigationState } from "@/constants/provider-details-routes";
import { getRouteDisplayCategory, getRouteDisplayIcon } from "@/constants/route-meta";
import { ROUTES } from "@/constants/routes.gen";
import { VISUAL_CATEGORIES } from "@/constants/visual-categories";
import { CreateProviderDialog } from "@/features/providers/components/CreateProviderDialog";
import { DeleteProviderDialog } from "@/features/providers/components/DeleteProviderDialog";
import { EditProviderDialog } from "@/features/providers/components/EditProviderDialog";
import { ProviderTableRow } from "@/features/providers/components/ProviderTableRow";
import { useProviders } from "@/hooks/api/useProviders";
import { usePageTitle } from "@/hooks/usePageTitle";
import type { ProviderResponse } from "@/types/api/types.gen";

type Provider = ProviderResponse;

export const ProvidersPage = () => {
  const { t } = useTranslation();
  const navigate = useNavigate();
  usePageTitle(t("providers.title"));
  const [createDialogOpen, setCreateDialogOpen] = useState(false);
  const [editDialogOpen, setEditDialogOpen] = useState(false);
  const [deleteDialogOpen, setDeleteDialogOpen] = useState(false);
  const [selectedProvider, setSelectedProvider] = useState<Provider | null>(null);
  const category = getRouteDisplayCategory(ROUTES.ADMIN_PROVIDERS);
  const tone = VISUAL_CATEGORIES[category].tone;
  const ProvidersIcon = getRouteDisplayIcon(ROUTES.ADMIN_PROVIDERS);
  const backLink = getAdminDashboardBackLink(t("admin.dashboard.back"));
  const header = {
    title: t("providers.title"),
    icon: ProvidersIcon,
    iconClassName: tone.icon,
    iconSurfaceClassName: tone.surface,
  };

  const { data: providersData, isLoading, error, refetch } = useProviders();

  const handleEdit = (provider: Provider) => {
    setSelectedProvider(provider);
    setEditDialogOpen(true);
  };

  const handleDelete = (provider: Provider) => {
    setSelectedProvider(provider);
    setDeleteDialogOpen(true);
  };

  const handleSuccess = () => {
    refetch();
    setCreateDialogOpen(false);
    setEditDialogOpen(false);
    setDeleteDialogOpen(false);
    setSelectedProvider(null);
  };

  const handleProviderSaved = (provider: Provider) => {
    handleSuccess();
    const state: ProviderDetailsNavigationState = { backRoute: ROUTES.ADMIN_PROVIDERS };
    void navigate(getProviderDetailsPath(provider.id), { state });
  };

  if (error) {
    return (
      <ListPageTemplate backLink={backLink} header={header}>
        <PageTemplateSection>
          <PageSection>
            <PageState variant="error">
              {t("providers.errors.loadFailed")}: {error.detail?.[0]?.msg || t("common.errors.unknown")}
            </PageState>
          </PageSection>
        </PageTemplateSection>
      </ListPageTemplate>
    );
  }

  const providers = providersData?.providers || [];
  const isEmpty = providers.length === 0;

  return (
    <ListPageTemplate
      backLink={backLink}
      header={header}
      actions={
        <Button onClick={() => setCreateDialogOpen(true)}>
          <Plus className="h-4 w-4 mr-2" />
          {t("providers.actions.add")}
        </Button>
      }
    >
      <PageTemplateSection>
        <PageSection header={{ title: t("providers.listTitle"), category }}>
          {isLoading ? (
            <PageState variant="loading">{t("common.states.loading")}</PageState>
          ) : (
            <Table responsiveMode="adaptive" stickyHeader>
              <StickyTableHeader>
                <TableRow>
                  <TableHead className="hidden sm:table-cell">{t("providers.columns.id")}</TableHead>
                  <TableHead>{t("providers.columns.name")}</TableHead>
                  <TableHead className="hidden md:table-cell">{t("providers.columns.type")}</TableHead>
                  <TableHead className="hidden sm:table-cell">{t("providers.columns.baseUrl")}</TableHead>
                  <TableHead>{t("providers.columns.status")}</TableHead>
                  <TableHead className="hidden lg:table-cell">{t("providers.columns.createdAt")}</TableHead>
                  <TableHead className="hidden lg:table-cell">{t("providers.columns.resources")}</TableHead>
                  <TableHead className="text-right">{t("common.labels.actions")}</TableHead>
                </TableRow>
              </StickyTableHeader>
              <TableBody>
                {providers.map((provider) => (
                  <ProviderTableRow key={provider.id} provider={provider} onEdit={handleEdit} onDelete={handleDelete} />
                ))}
                {isEmpty && <TableStateRow colSpan={8}>{t("providers.empty")}</TableStateRow>}
              </TableBody>
            </Table>
          )}
        </PageSection>
      </PageTemplateSection>

      {/* Dialogs */}
      <CreateProviderDialog
        open={createDialogOpen}
        onOpenChange={setCreateDialogOpen}
        onSuccess={handleProviderSaved}
      />

      {selectedProvider && (
        <>
          <EditProviderDialog
            open={editDialogOpen}
            onOpenChange={setEditDialogOpen}
            provider={selectedProvider}
            onSuccess={handleProviderSaved}
          />
          <DeleteProviderDialog
            open={deleteDialogOpen}
            onOpenChange={setDeleteDialogOpen}
            provider={selectedProvider}
            onSuccess={handleSuccess}
          />
        </>
      )}
    </ListPageTemplate>
  );
};
