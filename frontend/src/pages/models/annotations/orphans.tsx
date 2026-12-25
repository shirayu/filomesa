import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router";
import { ROUTES } from "@/constants/routes.gen";
import { ModelManagementPageTemplate } from "@/features/models/components/ModelManagementPageTemplate";
import { ModelTransferPanelContainerContent } from "@/features/models/components/ModelTransferPanelContainer";
import { usePageTitle } from "@/hooks/usePageTitle";
import type { ModelAnnotationKey } from "@/types/semantic-types.gen";

export const ModelOrphansAnnotationsPage = () => {
  const { t } = useTranslation();
  const navigate = useNavigate();
  usePageTitle(t("models.area.title"));

  const navigateToCopyAnnotations = (source: ModelAnnotationKey, target?: ModelAnnotationKey) => {
    const params = new URLSearchParams({ source });
    if (target) {
      // lint: closed-contract-boundary-exempt - DOM URLSearchParams API only accepts raw string values
      params.set("target", target);
    }
    void navigate(`${ROUTES.MODELS_ANNOTATIONS_ROOT}?${params.toString()}`);
  };

  return (
    <ModelManagementPageTemplate activeTab="annotations/orphans">
      <ModelTransferPanelContainerContent mode="orphans" onCopyAnnotationsRequest={navigateToCopyAnnotations} />
    </ModelManagementPageTemplate>
  );
};
