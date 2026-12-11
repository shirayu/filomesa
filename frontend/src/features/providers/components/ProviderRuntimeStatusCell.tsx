import { Gauge } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { SurfaceIconButton } from "@/components/ui/surface-icon-button";
import { getProviderDetailsPath, type ProviderDetailsNavigationState } from "@/constants/provider-details-routes";
import { ROUTES } from "@/constants/routes.gen";
import type { ProviderId } from "@/types/semantic-types.gen";

interface ProviderRuntimeStatusCellProps {
  providerId: ProviderId;
}

export const ProviderRuntimeStatusCell = ({ providerId }: ProviderRuntimeStatusCellProps) => {
  const { t } = useTranslation();
  const state: ProviderDetailsNavigationState = { backRoute: ROUTES.ADMIN_PROVIDERS };

  return (
    <div className="flex items-center gap-1">
      <SurfaceIconButton asChild size="icon-sm">
        <Link
          to={getProviderDetailsPath(providerId)}
          state={state}
          aria-label={t("providers.runtimeStatus.openDetails")}
          title={t("providers.runtimeStatus.openDetails")}
        >
          <Gauge className="h-4 w-4" />
        </Link>
      </SurfaceIconButton>
    </div>
  );
};
