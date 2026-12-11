import { LogOut, MonitorSmartphone } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { PageSection, PageState } from "@/components/layout/body";
import { DashboardPageTemplate, getSettingsBackLink, PageTemplateSection } from "@/components/layout/page-templates";
import { RelativeTimestamp } from "@/components/RelativeTimestamp";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { DeleteTriggerButton } from "@/components/ui/delete-trigger-button";
import { IntentAlertDialog } from "@/components/ui/intent-alert-dialog";
import { StickyTableHeader, Table, TableBody, TableCell, TableHead, TableRow } from "@/components/ui/table";
import { getRouteDisplayCategory } from "@/constants/route-meta";
import { ROUTES } from "@/constants/routes.gen";
import { VISUAL_CATEGORIES } from "@/constants/visual-categories";
import { useAuthSessions, useRevokeAuthSession } from "@/hooks/api/useAuthSessions";
import { useAuth } from "@/hooks/auth/useAuth";
import { usePageTitle } from "@/hooks/usePageTitle";
import { useDateTime } from "@/lib/datetime";
import type { AuthSessionResponse } from "@/types/api/types.gen";
import type { AuthSessionId } from "@/types/semantic-types.gen";

interface SessionTableRowProps {
  session: AuthSessionResponse;
  isRevoking: boolean;
  hasFailed: boolean;
  onRequestRevoke: (authSessionId: AuthSessionId) => void;
  timestampUnavailableLabel: string;
  formatTime: (value: string) => string;
}

function SessionTableRow({
  session,
  isRevoking,
  hasFailed,
  onRequestRevoke,
  timestampUnavailableLabel,
  formatTime,
}: SessionTableRowProps) {
  const { t } = useTranslation();

  return (
    <TableRow data-testid="session-row">
      <TableCell className="break-all font-medium">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-sm text-muted-foreground">{session.auth_session_id}</span>
          {session.is_current ? (
            <Badge variant="default" data-testid="session-current-badge">
              {t("userSettings.sessions.current")}
            </Badge>
          ) : null}
        </div>
        <p className="mt-1 text-sm text-muted-foreground" data-testid="session-device-label">
          {session.device_label ?? t("userSettings.sessions.deviceUnavailable")}
        </p>
        {hasFailed ? (
          <p className="mt-1 text-sm text-destructive" data-testid="session-row-error">
            {t("userSettings.sessions.errors.revokeFailed")}
          </p>
        ) : null}
      </TableCell>
      <TableCell className="hidden md:table-cell">
        <RelativeTimestamp value={session.created_at} emptyLabel={timestampUnavailableLabel} formatTime={formatTime} />
      </TableCell>
      <TableCell className="hidden lg:table-cell">
        <RelativeTimestamp
          value={session.last_seen_at}
          emptyLabel={timestampUnavailableLabel}
          formatTime={formatTime}
        />
      </TableCell>
      <TableCell className="hidden lg:table-cell">
        <RelativeTimestamp value={session.expires_at} emptyLabel={timestampUnavailableLabel} formatTime={formatTime} />
      </TableCell>
      <TableCell className="whitespace-nowrap text-right">
        <DeleteTriggerButton
          size="icon-sm"
          disabled={session.is_current || isRevoking}
          onClick={() => onRequestRevoke(session.auth_session_id)}
          aria-label={t("userSettings.sessions.actions.revoke")}
          title={session.is_current ? t("userSettings.sessions.current") : t("userSettings.sessions.actions.revoke")}
          data-testid="session-revoke-button"
        />
      </TableCell>
    </TableRow>
  );
}

export function SettingsSessionsPage() {
  const { t } = useTranslation();
  const { formatDisplay } = useDateTime();
  const { logoutAllDevices, isLoggingOutAllDevices } = useAuth();
  const route = ROUTES.SETTINGS_SESSIONS_ROOT;
  const category = getRouteDisplayCategory(route);
  const tone = VISUAL_CATEGORIES[category].tone;
  usePageTitle(t("userSettings.sessions.title"));

  const { data, isLoading, isError } = useAuthSessions();
  const revokeSessionMutation = useRevokeAuthSession();
  const [pendingRevokeId, setPendingRevokeId] = useState<AuthSessionId | null>(null);
  const [logoutAllDialogOpen, setLogoutAllDialogOpen] = useState(false);

  const header = {
    title: t("userSettings.sessions.title"),
    icon: MonitorSmartphone,
    iconClassName: tone.icon,
    iconSurfaceClassName: tone.surface,
  };

  const sessions = data?.sessions ?? [];
  const otherActiveSessionCount = sessions.filter((session) => !session.is_current).length;
  const canOfferLogoutAll = !isLoading && !isError && otherActiveSessionCount >= 1;

  const pendingRevokeSession: AuthSessionResponse | undefined = sessions.find(
    (session) => session.auth_session_id === pendingRevokeId,
  );

  const handleRevokeConfirm = () => {
    if (!pendingRevokeId) return;
    revokeSessionMutation.mutate(pendingRevokeId, {
      onSuccess: () => setPendingRevokeId(null),
    });
  };

  const handleLogoutAllConfirm = () => {
    setLogoutAllDialogOpen(false);
    void logoutAllDevices();
  };

  return (
    <DashboardPageTemplate
      backLink={getSettingsBackLink(t("userSettings.dashboard.back"))}
      header={header}
      actions={
        canOfferLogoutAll ? (
          <Button
            variant="destructive"
            onClick={() => setLogoutAllDialogOpen(true)}
            data-testid="sessions-logout-all-trigger"
          >
            <LogOut className="mr-2 h-4 w-4" />
            {t("userSettings.sessions.actions.logoutAllDevices")}
          </Button>
        ) : null
      }
    >
      <PageTemplateSection>
        <PageSection header={{ title: t("userSettings.sessions.title"), category }}>
          <p className="text-sm text-muted-foreground">{t("userSettings.sessions.description")}</p>

          {isLoading ? (
            <PageState variant="loading">{t("common.states.loading")}</PageState>
          ) : isError ? (
            <PageState variant="error">{t("userSettings.sessions.errors.loadFailed")}</PageState>
          ) : sessions.length === 0 ? (
            <div data-testid="sessions-empty-state">
              <PageState variant="empty">{t("userSettings.sessions.empty")}</PageState>
            </div>
          ) : (
            <Table data-testid="sessions-table" responsiveMode="adaptive" stickyHeader>
              <StickyTableHeader>
                <TableRow>
                  <TableHead>{t("userSettings.sessions.columns.session")}</TableHead>
                  <TableHead className="hidden md:table-cell">{t("userSettings.sessions.columns.created")}</TableHead>
                  <TableHead className="hidden lg:table-cell">{t("userSettings.sessions.columns.lastSeen")}</TableHead>
                  <TableHead className="hidden lg:table-cell">{t("userSettings.sessions.columns.expires")}</TableHead>
                  <TableHead className="text-right">{t("userSettings.sessions.columns.actions")}</TableHead>
                </TableRow>
              </StickyTableHeader>
              <TableBody>
                {sessions.map((session) => (
                  <SessionTableRow
                    key={session.auth_session_id}
                    session={session}
                    isRevoking={
                      revokeSessionMutation.isPending && revokeSessionMutation.variables === session.auth_session_id
                    }
                    hasFailed={
                      revokeSessionMutation.isError && revokeSessionMutation.variables === session.auth_session_id
                    }
                    onRequestRevoke={setPendingRevokeId}
                    timestampUnavailableLabel={t("userSettings.sessions.timestampUnavailable")}
                    formatTime={formatDisplay}
                  />
                ))}
              </TableBody>
            </Table>
          )}
        </PageSection>
      </PageTemplateSection>

      <IntentAlertDialog
        state={{
          open: Boolean(pendingRevokeSession),
          onOpenChange: (open) => {
            if (!open) setPendingRevokeId(null);
          },
        }}
        content={{
          intent: "destructive",
          icon: MonitorSmartphone,
          title: t("userSettings.sessions.revoke.title"),
          description: t("userSettings.sessions.revoke.message"),
          cancelLabel: t("userSettings.sessions.revoke.cancel"),
        }}
        actions={{
          primary: {
            label: t("userSettings.sessions.revoke.confirm"),
            loadingLabel: t("common.states.saving"),
            loading: revokeSessionMutation.isPending,
            variant: "destructive",
            icon: MonitorSmartphone,
            onClick: handleRevokeConfirm,
          },
        }}
      />

      <IntentAlertDialog
        state={{
          open: logoutAllDialogOpen,
          onOpenChange: setLogoutAllDialogOpen,
        }}
        content={{
          intent: "destructive",
          icon: LogOut,
          title: t("userSettings.sessions.logoutAll.title"),
          description:
            otherActiveSessionCount === 1
              ? t("userSettings.sessions.logoutAll.messageOne", { count: otherActiveSessionCount })
              : t("userSettings.sessions.logoutAll.messageOther", { count: otherActiveSessionCount }),
          cancelLabel: t("userSettings.sessions.logoutAll.cancel"),
        }}
        actions={{
          primary: {
            label: t("userSettings.sessions.logoutAll.confirm"),
            loadingLabel: t("common.states.saving"),
            loading: isLoggingOutAllDevices,
            variant: "destructive",
            icon: LogOut,
            onClick: handleLogoutAllConfirm,
          },
        }}
      />
    </DashboardPageTemplate>
  );
}
