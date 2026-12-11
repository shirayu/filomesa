import { Bell } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { useNotificationCenter } from "./NotificationCenterProvider";
import { useNotificationHistory } from "./NotificationProvider";

export const NotificationBell = () => {
  const { t } = useTranslation();
  const history = useNotificationHistory();
  const { openCenter } = useNotificationCenter();
  const unreadCount = history.filter((item) => !item.read).length;

  return (
    <Button
      type="button"
      variant="ghost"
      size="icon-sm"
      onClick={openCenter}
      className="relative"
      aria-label={
        unreadCount > 0 ? t("notifications.bell.unreadCount", { count: unreadCount }) : t("notifications.bell.label")
      }
    >
      <Bell className="h-4 w-4" />
      {unreadCount > 0 && (
        <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-destructive px-1 text-[10px] font-semibold leading-none text-destructive-foreground">
          {unreadCount > 9 ? "9+" : unreadCount}
        </span>
      )}
    </Button>
  );
};
