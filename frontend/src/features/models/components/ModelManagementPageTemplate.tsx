import { MessageSquare } from "lucide-react";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { TabbedPageTemplate } from "@/components/layout/page-templates";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ROUTES } from "@/constants/routes.gen";
import { VISUAL_CATEGORIES } from "@/constants/visual-categories";
import { formatNumber } from "@/utils/formatNumber";
import { ModelCatalogProvider, useModelCatalog } from "../hooks/useModelCatalog";

type ModelManagementTab = "models" | "labels" | "label-groups" | "annotations" | "annotations/orphans";

type ModelManagementPageTemplateProps = {
  activeTab: ModelManagementTab;
  children: ReactNode;
};

const ModelManagementPageTemplateContent = ({ activeTab, children }: ModelManagementPageTemplateProps) => {
  const { t } = useTranslation();
  const { viewModel } = useModelCatalog();
  const ModelsIcon = VISUAL_CATEGORIES.models.icon;
  const modelsTone = VISUAL_CATEGORIES.models.tone;
  const orphansAnnotationsCount = viewModel.items.filter((item) => !item.available && item.annotation !== null).length;

  return (
    <TabbedPageTemplate
      header={{
        title: t("models.area.title"),
        description: t("models.area.description"),
        icon: ModelsIcon,
        iconClassName: modelsTone.icon,
        iconSurfaceClassName: modelsTone.surface,
      }}
      actions={
        <Button asChild variant="outline" className="w-fit">
          <Link to={ROUTES.CHAT}>
            <MessageSquare className="mr-2 h-4 w-4" />
            {t("models.area.backToChat")}
          </Link>
        </Button>
      }
      tabsLabel={t("models.area.tabs.label")}
      tabs={[
        { to: ROUTES.MODELS_ROOT, label: t("models.area.tabs.models"), active: activeTab === "models" },
        { to: ROUTES.MODELS_LABELS, label: t("models.area.tabs.labels"), active: activeTab === "labels" },
        {
          to: ROUTES.MODELS_LABEL_GROUPS,
          label: t("models.area.tabs.labelGroups"),
          active: activeTab === "label-groups",
        },
        {
          to: ROUTES.MODELS_ANNOTATIONS_ROOT,
          label: t("models.area.tabs.copyAnnotations"),
          active: activeTab === "annotations",
        },
        {
          to: ROUTES.MODELS_ANNOTATIONS_ORPHANS,
          label: t("models.area.tabs.orphansAnnotations"),
          active: activeTab === "annotations/orphans",
          badge:
            orphansAnnotationsCount > 0 ? (
              <Badge variant="destructive">{formatNumber(orphansAnnotationsCount)}</Badge>
            ) : null,
        },
      ]}
    >
      {children}
    </TabbedPageTemplate>
  );
};

export const ModelManagementPageTemplate = (props: ModelManagementPageTemplateProps) => (
  <ModelCatalogProvider>
    <ModelManagementPageTemplateContent {...props} />
  </ModelCatalogProvider>
);
