import { LogOut, MonitorSmartphone } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { IntentAlertDialog } from "@/components/ui/intent-alert-dialog";
import { useAuthSessions } from "@/hooks/api/useAuthSessions";
import { useAuth } from "@/hooks/auth/useAuth";
import { cn } from "@/lib/utils";

interface LogoutButtonProps {
  className?: string;
  title?: string;
}

export const LogoutButton = ({ className, title }: LogoutButtonProps) => {
  const { t } = useTranslation();
  const { logout, logoutAllDevices, isLoggingOutAllDevices } = useAuth();
  const [showLogoutDialog, setShowLogoutDialog] = useState(false);
  const [showLogoutAllDialog, setShowLogoutAllDialog] = useState(false);

  // Only query the session list while a dialog that needs the count is open,
  // to avoid an unnecessary background query for the common case where the
  // user never opens the logout menu.
  const sessionsQuery = useAuthSessions({ enabled: showLogoutDialog || showLogoutAllDialog });
  const sessions = sessionsQuery.data?.sessions ?? [];
  const otherActiveSessionCount = sessions.filter((session) => !session.is_current).length;
  const sessionCountKnown = !sessionsQuery.isLoading && !sessionsQuery.isError;
  const canOfferLogoutAll = sessionCountKnown && otherActiveSessionCount >= 1;

  const handleLogoutClick = () => {
    setShowLogoutDialog(true);
  };

  const handleLogoutConfirm = () => {
    logout();
    setShowLogoutDialog(false);
  };

  const handleLogoutAllConfirm = () => {
    void logoutAllDevices();
    setShowLogoutAllDialog(false);
  };

  const handleOpenLogoutAllFromNormalDialog = () => {
    setShowLogoutDialog(false);
    setShowLogoutAllDialog(true);
  };

  const otherSessionsMessage =
    otherActiveSessionCount === 1
      ? t("common.dialogs.logout.messageWithOtherSessionsOne", { count: otherActiveSessionCount })
      : t("common.dialogs.logout.messageWithOtherSessionsOther", { count: otherActiveSessionCount });
  const normalLogoutDescription = !sessionCountKnown
    ? t("common.dialogs.logout.message")
    : otherActiveSessionCount > 0
      ? otherSessionsMessage
      : t("common.dialogs.logout.message");

  return (
    <>
      <Button
        variant="ghost"
        size="icon-sm"
        onClick={handleLogoutClick}
        className={cn(className, "cursor-pointer")}
        title={title || t("common.actions.logout")}
        data-testid="logout-button"
      >
        <LogOut className="h-4 w-4" />
      </Button>

      <IntentAlertDialog
        state={{
          open: showLogoutDialog,
          onOpenChange: setShowLogoutDialog,
        }}
        content={{
          intent: "info",
          icon: LogOut,
          title: t("common.dialogs.logout.title"),
          description: normalLogoutDescription,
          cancelLabel: t("common.dialogs.logout.cancel"),
        }}
        actions={{
          primary: {
            label: t("common.dialogs.logout.confirm"),
            variant: "default",
            icon: LogOut,
            onClick: handleLogoutConfirm,
          },
          secondary: canOfferLogoutAll
            ? {
                label: t("common.dialogs.logoutAll.trigger"),
                variant: "outline",
                icon: MonitorSmartphone,
                onClick: handleOpenLogoutAllFromNormalDialog,
              }
            : undefined,
        }}
      />

      <IntentAlertDialog
        state={{
          open: showLogoutAllDialog,
          onOpenChange: setShowLogoutAllDialog,
        }}
        content={{
          intent: "destructive",
          icon: MonitorSmartphone,
          title: t("common.dialogs.logoutAll.title"),
          description:
            otherActiveSessionCount === 1
              ? t("common.dialogs.logoutAll.messageOne", { count: otherActiveSessionCount })
              : t("common.dialogs.logoutAll.messageOther", { count: otherActiveSessionCount }),
          cancelLabel: t("common.dialogs.logoutAll.cancel"),
        }}
        actions={{
          primary: {
            label: t("common.dialogs.logoutAll.confirm"),
            loadingLabel: t("common.states.saving"),
            loading: isLoggingOutAllDevices,
            variant: "destructive",
            icon: MonitorSmartphone,
            onClick: handleLogoutAllConfirm,
          },
        }}
      />
    </>
  );
};
