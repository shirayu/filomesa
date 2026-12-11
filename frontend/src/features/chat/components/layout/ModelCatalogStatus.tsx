import { PlugZap, RefreshCw } from "lucide-react";
import { Link } from "react-router";
import { InlineNotice } from "@/components/layout/body";
import { Button } from "@/components/ui/button";
import { ROUTES } from "@/constants/routes.gen";
import type { ModelAvailability } from "@/types/api/types.gen";

export interface ModelCatalogStatusProps {
  hasReceivedData: boolean;
  hasModels: boolean;
  queryError: unknown | null;
  availability: ModelAvailability | null;
  onRefresh: () => void;
  canConfigureProviders?: boolean;
  t: (key: string) => string;
}

const ProviderCta = ({
  canConfigureProviders,
  prominent = false,
  t,
}: {
  canConfigureProviders: boolean;
  prominent?: boolean;
  t: (key: string) => string;
}) =>
  canConfigureProviders ? (
    <Button asChild variant={prominent ? "default" : "outline"} size="sm">
      <Link to={ROUTES.ADMIN_PROVIDERS} data-testid="model-catalog-admin-cta">
        {t("chat.models.catalog.adminCta")}
      </Link>
    </Button>
  ) : (
    <span data-testid="model-catalog-ask-admin" className="text-muted-foreground">
      {t("chat.models.catalog.askAdmin")}
    </span>
  );

const RefreshAction = ({ onRefresh, t }: { onRefresh: () => void; t: (key: string) => string }) => (
  <Button variant="ghost" size="sm" onClick={onRefresh} data-testid="model-catalog-refresh">
    <RefreshCw className="h-3.5 w-3.5" />
    {t("chat.models.catalog.refresh")}
  </Button>
);

const NoActiveProviderState = ({
  canConfigureProviders,
  showCta = true,
  t,
}: {
  canConfigureProviders: boolean;
  showCta?: boolean;
  t: (key: string) => string;
}) => (
  <div data-testid="model-catalog-empty-state">
    <InlineNotice
      variant="warning"
      icon={PlugZap}
      title={<span data-testid="model-catalog-message">{t("chat.models.catalog.noActiveProviderTitle")}</span>}
    >
      <p>{t("chat.models.catalog.noActiveProviderDescription")}</p>
      {showCta ? (
        <div className="mt-2">
          <ProviderCta canConfigureProviders={canConfigureProviders} prominent t={t} />
        </div>
      ) : null}
    </InlineNotice>
  </div>
);

// Owns the localized empty/warning/error projection shared by the Chat header and workflow
// picker catalog surfaces. Missing/normal empty states derive their meaning from the Backend
// availability contract instead of being guessed from an empty models array, so an API outage or
// partial provider failure is never displayed as "no provider configured".
export const ModelCatalogStatus = ({
  hasReceivedData,
  hasModels,
  queryError,
  availability,
  onRefresh,
  canConfigureProviders = false,
  t,
}: ModelCatalogStatusProps) => {
  if (!hasReceivedData) {
    if (queryError) {
      return (
        <div className="flex flex-col gap-2 px-2 py-2 text-sm text-muted-foreground" data-testid="model-catalog-status">
          <span data-testid="model-catalog-message">{t("chat.models.catalog.loadError")}</span>
          <div>
            <RefreshAction onRefresh={onRefresh} t={t} />
          </div>
        </div>
      );
    }
    return null;
  }

  const staleWarning = queryError ? (
    <span data-testid="model-catalog-stale-warning" className="text-muted-foreground">
      {t("chat.models.catalog.staleWarning")}
    </span>
  ) : null;

  if (availability === "partial-failure") {
    return (
      <div className="flex flex-col gap-2 px-2 py-2 text-sm text-muted-foreground" data-testid="model-catalog-status">
        <span data-testid="model-catalog-message">{t("chat.models.catalog.partialFailure")}</span>
        {staleWarning}
        <div>
          <RefreshAction onRefresh={onRefresh} t={t} />
        </div>
      </div>
    );
  }

  if (availability === "no-active-provider") {
    if (queryError) {
      return (
        <div className="flex flex-col gap-2 px-2 py-2 text-sm text-muted-foreground" data-testid="model-catalog-status">
          <NoActiveProviderState canConfigureProviders={canConfigureProviders} showCta={false} t={t} />
          {staleWarning}
          <div>
            <RefreshAction onRefresh={onRefresh} t={t} />
          </div>
        </div>
      );
    }

    return (
      <div className="px-2 py-2 text-sm" data-testid="model-catalog-status">
        <NoActiveProviderState canConfigureProviders={canConfigureProviders} t={t} />
      </div>
    );
  }

  if (availability === "no-models") {
    return (
      <div className="flex flex-col gap-2 px-2 py-2 text-sm text-muted-foreground" data-testid="model-catalog-status">
        <span data-testid="model-catalog-message">{t("chat.models.catalog.noModels")}</span>
        {staleWarning}
        {queryError ? (
          <div>
            <RefreshAction onRefresh={onRefresh} t={t} />
          </div>
        ) : (
          <ProviderCta canConfigureProviders={canConfigureProviders} t={t} />
        )}
      </div>
    );
  }

  if (!hasModels && availability === null) {
    return (
      <div className="flex flex-col gap-2 px-2 py-2 text-sm text-muted-foreground" data-testid="model-catalog-status">
        <span data-testid="model-catalog-message">{t("chat.models.catalog.unknown")}</span>
        {staleWarning}
        <div>
          <RefreshAction onRefresh={onRefresh} t={t} />
        </div>
      </div>
    );
  }

  if (staleWarning) {
    return (
      <div className="flex flex-col gap-2 px-2 py-2 text-sm text-muted-foreground" data-testid="model-catalog-status">
        {staleWarning}
        <div>
          <RefreshAction onRefresh={onRefresh} t={t} />
        </div>
      </div>
    );
  }

  return null;
};
