import { useTranslation } from "react-i18next";
import { ModelLibraryLabelsTab } from "@/features/models/components/ModelLibraryPage";
import { ModelManagementPageTemplate } from "@/features/models/components/ModelManagementPageTemplate";
import { usePageTitle } from "@/hooks/usePageTitle";

export const ModelLabelsPage = () => {
  const { t } = useTranslation();
  usePageTitle(t("models.area.title"));

  return (
    <ModelManagementPageTemplate activeTab="labels">
      <ModelLibraryLabelsTab />
    </ModelManagementPageTemplate>
  );
};
