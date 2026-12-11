import { UserRound } from "lucide-react";
import { useTranslation } from "react-i18next";
import { PageSection } from "@/components/layout/body";
import { DashboardPageTemplate, getSettingsBackLink, PageTemplateSection } from "@/components/layout/page-templates";
import { getRouteDisplayCategory } from "@/constants/route-meta";
import { ROUTES } from "@/constants/routes.gen";
import { VISUAL_CATEGORIES } from "@/constants/visual-categories";
import { ProfileForm } from "@/features/account/components/ProfileForm";
import { useAuth } from "@/hooks/auth/useAuth";
import { usePageTitle } from "@/hooks/usePageTitle";

export function SettingsProfilePage() {
  const { t } = useTranslation();
  const { user, isLoading } = useAuth();
  const route = ROUTES.SETTINGS_PROFILE_ROOT;
  const category = getRouteDisplayCategory(route);
  const tone = VISUAL_CATEGORIES[category].tone;
  usePageTitle(t("userSettings.dashboard.cards./settings/profile.title"));

  const header = {
    title: t("userSettings.dashboard.cards./settings/profile.title"),
    icon: UserRound,
    iconClassName: tone.icon,
    iconSurfaceClassName: tone.surface,
  };

  return (
    <DashboardPageTemplate backLink={getSettingsBackLink(t("userSettings.dashboard.back"))} header={header}>
      <PageTemplateSection>
        {isLoading || !user ? (
          <div>{t("common.states.loading")}</div>
        ) : (
          <PageSection header={{ title: t("userSettings.account.profile.title"), category }}>
            <ProfileForm user={user} />
          </PageSection>
        )}
      </PageTemplateSection>
    </DashboardPageTemplate>
  );
}
