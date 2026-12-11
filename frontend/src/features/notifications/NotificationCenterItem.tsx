import { X } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { useOptionalDateTime } from "@/lib/datetime";
import { cn } from "@/lib/utils";
import type { NotificationHistoryItem } from "@/types/notifications";
import { getNotificationLevelVisual } from "./levelVisual";
import { NotificationDetailPanel } from "./NotificationDetailPanel";
import { toNotificationDetailViewModel } from "./notificationDetailViewModel";

interface NotificationCenterItemProps {
  item: NotificationHistoryItem;
  expanded: boolean;
  onToggle: (id: string) => void;
  onDismiss: (id: string) => void;
}

export const NotificationCenterItem = ({ item, expanded, onToggle, onDismiss }: NotificationCenterItemProps) => {
  const { t } = useTranslation();
  const { formatDisplay } = useOptionalDateTime();
  const visual = getNotificationLevelVisual(item.level);
  const Icon = visual.icon;
  const time = formatDisplay(new Date(item.createdAt).toISOString());

  return (
    <div className={cn("text-sm", !item.read && "bg-accent/40")}>
      <div className="flex min-w-0 items-start gap-2 p-3">
        <button
          type="button"
          onClick={() => onToggle(item.id)}
          aria-expanded={expanded}
          className="flex min-w-0 flex-1 flex-col items-start gap-1 text-left"
        >
          <div className="flex min-w-0 w-full flex-wrap items-center gap-2">
            <span
              className={cn(
                "inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-xs font-semibold",
                visual.surfaceClassName,
              )}
            >
              <Icon className="h-3 w-3" />
              {t(`notifications.center.levels.${item.level}`)}
            </span>
            <span className="truncate text-xs text-muted-foreground">
              {t(`notifications.center.sources.${item.source}`)}
            </span>
            <span className="ml-auto shrink-0 text-xs text-muted-foreground">{time}</span>
          </div>
          {item.title && <p className="w-full truncate font-medium">{item.title}</p>}
          <p className={cn("w-full break-words text-muted-foreground", !expanded && "line-clamp-2")}>{item.message}</p>
        </button>
        <Button
          type="button"
          size="icon-sm"
          variant="ghost"
          className="shrink-0"
          onClick={() => onDismiss(item.id)}
          aria-label={t("notifications.center.dismiss")}
        >
          <X className="h-3.5 w-3.5" />
        </Button>
      </div>
      {expanded && (
        <div className="border-t border-border/70 px-3 pb-3 pt-3">
          <NotificationDetailPanel viewModel={toNotificationDetailViewModel(item)} />
        </div>
      )}
    </div>
  );
};
