import type { TFunction } from "i18next";
import { RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";

type ModelTransferPanelHeaderProps = {
  mode: "copy" | "orphans";
  isLoading: boolean;
  onRefresh: () => void;
  t: TFunction;
};

export function ModelTransferPanelHeader({ mode, isLoading, onRefresh, t }: ModelTransferPanelHeaderProps) {
  return (
    <div className="flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
      <div>
        <h2 className="text-xl font-semibold">
          {mode === "copy" ? t("models.transfer.copyTitle") : t("models.transfer.orphansTitle")}
        </h2>
        <p className="text-sm text-muted-foreground">
          {mode === "copy" ? t("models.transfer.copyDescription") : t("models.transfer.orphansDescription")}
        </p>
      </div>
      <Button type="button" variant="outline" onClick={onRefresh} disabled={isLoading}>
        <RefreshCw className={`mr-2 h-4 w-4 ${isLoading ? "animate-spin" : ""}`} />
        {t("common.actions.refresh")}
      </Button>
    </div>
  );
}
