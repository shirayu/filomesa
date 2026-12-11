import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import type { StatusResponse } from "@/types/api/types.gen";

interface StatusBadgeProps {
  isHealthy: boolean;
  healthyLabel: string;
  unhealthyLabel: string;
  description: string;
}

const StatusBadge = ({ isHealthy, healthyLabel, unhealthyLabel, description }: StatusBadgeProps) => {
  return (
    <div className="text-center">
      <div className="mb-2">
        <Badge variant={isHealthy ? "default" : "destructive"} className="text-sm">
          {isHealthy ? healthyLabel : unhealthyLabel}
        </Badge>
      </div>
      <div className="text-sm text-muted-foreground">{description}</div>
    </div>
  );
};

interface SystemStatusGridProps {
  systemStatus: StatusResponse;
}

export const SystemStatusGrid = ({ systemStatus }: SystemStatusGridProps) => {
  const { t } = useTranslation();

  return (
    <div className="grid grid-cols-1 sm:grid-cols-3 gap-6">
      <StatusBadge
        isHealthy={systemStatus.status === "healthy"}
        healthyLabel={t("system.status.healthy")}
        unhealthyLabel={t("system.status.unhealthy")}
        description={t("admin.dashboard.labels.systemStatus")}
      />
      <StatusBadge
        isHealthy={systemStatus.database.connected}
        healthyLabel={t("system.database.connected")}
        unhealthyLabel={t("system.database.disconnected")}
        description={t("admin.dashboard.labels.databaseConnection")}
      />
      <StatusBadge
        isHealthy={systemStatus.storage.connected}
        healthyLabel={t("system.storage.reachable")}
        unhealthyLabel={t("system.storage.unreachable")}
        description={t("admin.dashboard.labels.storageBucketReachability")}
      />
    </div>
  );
};
