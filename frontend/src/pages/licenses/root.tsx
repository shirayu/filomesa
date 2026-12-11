import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { PageSection, PageState } from "@/components/layout/body";
import { DashboardPageTemplate, getSettingsBackLink, PageTemplateSection } from "@/components/layout/page-templates";
import { getRouteDisplayCategory, getRouteDisplayIcon } from "@/constants/route-meta";
import { ROUTES } from "@/constants/routes.gen";
import { VISUAL_CATEGORIES } from "@/constants/visual-categories";
import { type LicenseInventory, LicenseInventoryContent, LicenseInventorySchema } from "@/features/licenses/inventory";
import { usePageTitle } from "@/hooks/usePageTitle";
import applicationLicenseText from "../../../../LICENSE.txt?raw";

type LoadState = { status: "loading" } | { status: "error" } | { status: "ready"; inventory: LicenseInventory };

export function LicensesPage() {
  const { t } = useTranslation();
  const [state, setState] = useState<LoadState>({ status: "loading" });
  usePageTitle(t("licenses.title"));
  const route = ROUTES.LICENSES;
  const Icon = getRouteDisplayIcon(route);
  const category = getRouteDisplayCategory(route);
  const tone = VISUAL_CATEGORIES[category].tone;

  useEffect(() => {
    const controller = new AbortController();
    const loadInventory = async () => {
      try {
        const response = await fetch("/licenses.json", { signal: controller.signal });
        if (!response.ok) throw new Error("license inventory request failed");
        const parsed = LicenseInventorySchema.safeParse(await response.json());
        if (!parsed.success) throw new Error("license inventory schema is invalid");
        setState({ status: "ready", inventory: parsed.data });
      } catch {
        if (!controller.signal.aborted) setState({ status: "error" });
      }
    };
    void loadInventory();
    return () => controller.abort();
  }, []);

  return (
    <DashboardPageTemplate
      backLink={getSettingsBackLink(t("userSettings.dashboard.back"))}
      header={{
        title: t("licenses.title"),
        description: t("licenses.description"),
        icon: Icon,
        iconClassName: tone.icon,
        iconSurfaceClassName: tone.surface,
      }}
    >
      <PageTemplateSection>
        <PageSection header={{ title: t("licenses.applicationSectionTitle"), category }}>
          <div className="min-w-0">
            <h3 className="font-semibold">{t("licenses.applicationName")}</h3>
            <p className="mt-1 text-sm text-muted-foreground">{t("licenses.applicationLicense")}</p>
            <details className="mt-4 min-w-0">
              <summary className="min-h-10 cursor-pointer py-2 text-sm font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
                {t("licenses.applicationTextLabel")}
              </summary>
              <pre className="mt-3 max-h-[60vh] overflow-auto whitespace-pre-wrap break-words rounded-md bg-muted p-4 text-xs leading-relaxed">
                {applicationLicenseText}
              </pre>
            </details>
          </div>
        </PageSection>
      </PageTemplateSection>
      <PageTemplateSection>
        <PageSection header={{ title: t("licenses.thirdPartySectionTitle"), category }}>
          {state.status === "loading" ? <PageState variant="loading">{t("licenses.loading")}</PageState> : null}
          {state.status === "error" ? <PageState variant="error">{t("licenses.loadError")}</PageState> : null}
          {state.status === "ready" ? <LicenseInventoryContent inventory={state.inventory} /> : null}
        </PageSection>
      </PageTemplateSection>
    </DashboardPageTemplate>
  );
}
