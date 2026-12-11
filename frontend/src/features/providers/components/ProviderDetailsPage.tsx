import { RefreshCw } from "lucide-react";
import type { ReactNode } from "react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useLocation, useParams } from "react-router";
import { PageDetailTable, PageDetailTableRow, PageSection } from "@/components/layout/body";
import { ListPageTemplate } from "@/components/layout/page-templates";
import { ProviderRuntimeStatusSummary } from "@/components/ProviderRuntimeStatusSummary";
import { RelativeTimestamp } from "@/components/RelativeTimestamp";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import type { ProviderDetailsNavigationState } from "@/constants/provider-details-routes";
import { getRouteDisplayCategory, getRouteDisplayIcon } from "@/constants/route-meta";
import { ROUTES } from "@/constants/routes.gen";
import { VISUAL_CATEGORIES, type VisualCategory } from "@/constants/visual-categories";
import { useLlamaSwapConfig } from "@/hooks/api/useLlamaSwapConfig";
import { useProviderStatus } from "@/hooks/api/useProviderStatus";
import { useProviders } from "@/hooks/api/useProviders";
import { useOptionalAuth } from "@/hooks/auth/useAuth";
import { usePageTitle } from "@/hooks/usePageTitle";
import type { ProviderRuntimeStatusResponse } from "@/types/api/types.gen";
import { trustedProviderId } from "@/types/semantic-types.gen";
import type { TranslationFunction } from "@/types/translation";
import { LLAMA_SWAP_PROVIDER_TYPE } from "@/utils/providerPresets";
import { LlamaSwapReadbackSection } from "./LlamaSwapReadbackSection";

const AUTO_REFRESH_INTERVAL_MS = 15_000;

export const ProviderDetailsPage = () => {
  const { t } = useTranslation();
  const location = useLocation();
  const { providerId: providerIdParam } = useParams();
  const category = getRouteDisplayCategory(ROUTES.ADMIN_PROVIDERS);
  const tone = VISUAL_CATEGORIES[category].tone;
  const ProvidersIcon = getRouteDisplayIcon(ROUTES.ADMIN_PROVIDERS);
  const providerId = providerIdParam ? trustedProviderId(providerIdParam) : null;
  const [autoRefresh, setAutoRefresh] = useState(true);
  const { user } = useOptionalAuth();
  const isAdmin = user?.role === "admin";
  const backRoute = resolveBackRoute(location.state, isAdmin);
  const providerConfigQuery = useProviders(true, { enabled: isAdmin && Boolean(providerId) });
  const provider = providerConfigQuery.data?.providers.find((candidate) => candidate.id === providerId);
  const isLlamaSwap = provider?.provider_type === LLAMA_SWAP_PROVIDER_TYPE;
  const llamaSwapReadbackQuery = useLlamaSwapConfig(providerId, {
    enabled: isAdmin && isLlamaSwap && Boolean(providerId),
  });

  usePageTitle(
    providerIdParam
      ? t("providers.detail.titleWithProvider", { provider: providerIdParam })
      : t("providers.detail.title"),
  );

  const statusQuery = useProviderStatus(providerId, {
    enabled: Boolean(providerId),
    refetchIntervalMs: autoRefresh ? AUTO_REFRESH_INTERVAL_MS : false,
  });

  return (
    <ListPageTemplate
      header={{
        title: t("providers.detail.title"),
        description: providerIdParam,
        icon: ProvidersIcon,
        iconClassName: tone.icon,
        iconSurfaceClassName: tone.surface,
      }}
      backLink={
        backRoute === ROUTES.ADMIN_PROVIDERS
          ? { to: ROUTES.ADMIN_PROVIDERS, label: t("providers.detail.openProviderManagement") }
          : { to: ROUTES.MODELS_ROOT, label: t("models.area.title") }
      }
    >
      {!providerIdParam ? <ProviderDetailsMessage message={t("providers.detail.notFound")} /> : null}

      <ProviderRuntimeStatusSection
        category={category}
        status={statusQuery.data}
        statusLoading={statusQuery.isLoading}
        statusError={statusQuery.error}
        statusActions={
          <ProviderStatusActions
            autoRefresh={autoRefresh}
            isFetching={statusQuery.isFetching}
            canRefresh={Boolean(providerId)}
            onAutoRefreshChange={setAutoRefresh}
            onRefresh={() => void statusQuery.refetch()}
            t={t}
          />
        }
        t={t}
      />
      {isAdmin && isLlamaSwap && <LlamaSwapReadbackSection category={category} readback={llamaSwapReadbackQuery} />}
    </ListPageTemplate>
  );
};

const resolveBackRoute = (state: unknown, isAdmin: boolean): ProviderDetailsNavigationState["backRoute"] => {
  if (typeof state === "object" && state !== null && "backRoute" in state) {
    const backRoute = state.backRoute;
    if (backRoute === ROUTES.ADMIN_PROVIDERS || backRoute === ROUTES.MODELS_ROOT) {
      return backRoute;
    }
  }
  return isAdmin ? ROUTES.ADMIN_PROVIDERS : ROUTES.MODELS_ROOT;
};

interface ProviderStatusActionsProps {
  autoRefresh: boolean;
  isFetching: boolean;
  canRefresh: boolean;
  onAutoRefreshChange: (checked: boolean) => void;
  onRefresh: () => void;
  t: TranslationFunction;
}

const ProviderStatusActions = ({
  autoRefresh,
  isFetching,
  canRefresh,
  onAutoRefreshChange,
  onRefresh,
  t,
}: ProviderStatusActionsProps) => (
  <div className="flex min-w-0 flex-wrap items-center gap-3">
    <div className="flex min-w-0 items-center gap-2 text-sm">
      <Switch
        checked={autoRefresh}
        onCheckedChange={onAutoRefreshChange}
        aria-label={t("providers.detail.autoRefresh")}
      />
      <span className="min-w-0 break-words">{t("providers.detail.autoRefresh")}</span>
    </div>
    <Button
      type="button"
      variant="outline"
      size="sm"
      className="gap-2"
      disabled={!canRefresh || isFetching}
      onClick={onRefresh}
    >
      <RefreshCw className={`h-4 w-4 ${isFetching ? "animate-spin" : ""}`} />
      {t("providers.runtimeStatus.refresh")}
    </Button>
  </div>
);

const ProviderDetailsMessage = ({ message }: { message: string }) => (
  <p className="text-muted-foreground text-sm">{message}</p>
);

interface ProviderRuntimeStatusSectionProps {
  category: VisualCategory;
  status: ProviderRuntimeStatusResponse | undefined;
  statusLoading: boolean;
  statusError: unknown;
  statusActions: ReactNode;
  t: TranslationFunction;
}

const ProviderRuntimeStatusSection = ({
  category,
  status,
  statusLoading,
  statusError,
  statusActions,
  t,
}: ProviderRuntimeStatusSectionProps) => (
  <PageSection
    header={{ title: t("providers.detail.statusTitle"), category, actions: statusActions }}
    contentClassName="space-y-4"
  >
    <StatusTimeGrid checkedAt={status?.checked_at} sampledAt={status?.performance?.sampled_at} t={t} />
    <ProviderRuntimeStatusSummary
      status={{ data: status, isLoading: statusLoading, error: statusError }}
      t={t}
      variant="detail"
      category={category}
    />
  </PageSection>
);

interface StatusTimeGridProps {
  checkedAt: string | undefined;
  sampledAt: string | undefined;
  t: TranslationFunction;
}

const StatusTimeGrid = ({ checkedAt, sampledAt, t }: StatusTimeGridProps) => (
  <PageDetailTable label={t("providers.detail.statusTitle")}>
    <PageDetailTableRow
      label={t("providers.runtimeStatus.sampledAt")}
      value={<RelativeTimestamp value={sampledAt} emptyLabel="-" />}
    />
    <PageDetailTableRow
      label={t("providers.runtimeStatus.checkedAt")}
      value={<RelativeTimestamp value={checkedAt} emptyLabel="-" />}
    />
  </PageDetailTable>
);
