import { AlertCircle, CheckCircle2, Clock } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Badge, badgeVariants } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { UserMediaItemStatus } from "@/types/api/types.gen";

export function MediaStatusBadge({
  status,
  referencedSessionCount,
  displayName,
  onViewReferences,
}: {
  status: UserMediaItemStatus;
  referencedSessionCount?: number;
  displayName?: string;
  onViewReferences?: () => void;
}) {
  const { t } = useTranslation();
  const statusConfig: Record<UserMediaItemStatus, { icon: typeof Clock; className: string }> = {
    temporary: {
      icon: Clock,
      className:
        "border-orange-300 bg-orange-50 text-orange-800 dark:border-orange-800 dark:bg-orange-950 dark:text-orange-300",
    },
    in_use: {
      icon: CheckCircle2,
      className:
        "border-green-300 bg-green-50 text-green-800 dark:border-green-800 dark:bg-green-950 dark:text-green-300",
    },
    unreferenced: {
      icon: AlertCircle,
      className:
        "border-amber-300 bg-amber-50 text-amber-800 dark:border-amber-800 dark:bg-amber-950 dark:text-amber-300",
    },
  };
  const labelMap: Record<UserMediaItemStatus, string> = {
    temporary: t("media.status.temporary"),
    in_use:
      referencedSessionCount && referencedSessionCount > 0
        ? t("media.status.inUseWithCount", { count: referencedSessionCount })
        : t("media.status.in_use"),
    unreferenced: t("media.status.unreferenced"),
  };
  const { icon: Icon, className } = statusConfig[status];
  const isClickable = status === "in_use" && Boolean(referencedSessionCount) && Boolean(onViewReferences);

  if (isClickable) {
    return (
      <button
        type="button"
        onClick={onViewReferences}
        aria-label={t("media.actions.viewReferencesLabel", { name: displayName ?? "" })}
        className={cn(
          badgeVariants({ variant: "outline" }),
          "touch-target min-h-11 gap-1 cursor-pointer hover:opacity-80",
          className,
        )}
      >
        <Icon className="size-3" />
        {labelMap[status]}
      </button>
    );
  }

  return (
    <Badge variant="outline" className={`gap-1 ${className}`}>
      <Icon className="size-3" />
      {labelMap[status]}
    </Badge>
  );
}
