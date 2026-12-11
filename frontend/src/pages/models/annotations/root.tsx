import { useTranslation } from "react-i18next";
import { ModelManagementPageTemplate } from "@/features/models/components/ModelManagementPageTemplate";
import { ModelTransferPanelContainerContent } from "@/features/models/components/ModelTransferPanelContainer";
import { usePageTitle } from "@/hooks/usePageTitle";
import { useSafeSearchParams } from "@/hooks/useSafeSearchParams";
import { parseModelAnnotationKey } from "@/types/semantic-types.gen";

export const ModelCopyAnnotationsPage = () => {
  const { t } = useTranslation();
  const [searchParams] = useSafeSearchParams();
  usePageTitle(t("models.area.title"));
  const initialSource = searchParams.get("source");
  const initialTarget = searchParams.get("target");

  return (
    <ModelManagementPageTemplate activeTab="annotations">
      <ModelTransferPanelContainerContent
        mode="copy"
        initialSourceKey={initialSource ? parseModelAnnotationKey(initialSource) : null}
        initialTargetKey={initialTarget ? parseModelAnnotationKey(initialTarget) : null}
      />
    </ModelManagementPageTemplate>
  );
};
