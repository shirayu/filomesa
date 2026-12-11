import { KeyRound } from "lucide-react";
import { useTranslation } from "react-i18next";
import { PageSection } from "@/components/layout/body";
import { DashboardPageTemplate, getSettingsBackLink, PageTemplateSection } from "@/components/layout/page-templates";
import { getRouteDisplayCategory } from "@/constants/route-meta";
import { ROUTES } from "@/constants/routes.gen";
import { VISUAL_CATEGORIES } from "@/constants/visual-categories";
import { PasswordForm } from "@/features/account/components/PasswordForm";
import { useAuth } from "@/hooks/auth/useAuth";
import { usePageTitle } from "@/hooks/usePageTitle";

export function SettingsPasswordPage() {
  const { t } = useTranslation();
  const { isLoading, user } = useAuth();
  const route = ROUTES.SETTINGS_PASSWORD_ROOT;
  const category = getRouteDisplayCategory(route);
  const tone = VISUAL_CATEGORIES[category].tone;
  usePageTitle(t("userSettings.dashboard.cards./settings/password.title"));

  const header = {
    title: t("userSettings.dashboard.cards./settings/password.title"),
    icon: KeyRound,
    iconClassName: tone.icon,
    iconSurfaceClassName: tone.surface,
  };

  return (
    <DashboardPageTemplate backLink={getSettingsBackLink(t("userSettings.dashboard.back"))} header={header}>
      <PageTemplateSection>
        {isLoading || !user ? (
          <div>{t("common.states.loading")}</div>
        ) : (
          <PageSection header={{ title: t("userSettings.account.password.title"), category }}>
            <PasswordForm />
          </PageSection>
        )}
      </PageTemplateSection>
    </DashboardPageTemplate>
  );
}
