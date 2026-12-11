import { useTranslation } from "react-i18next";
import { ModelLibraryLabelGroupsTab } from "@/features/models/components/ModelLibraryLabelGroupsTab";
import { ModelManagementPageTemplate } from "@/features/models/components/ModelManagementPageTemplate";
import { usePageTitle } from "@/hooks/usePageTitle";

export const ModelLabelGroupsPage = () => {
  const { t } = useTranslation();
  usePageTitle(t("models.area.title"));

  return (
    <ModelManagementPageTemplate activeTab="label-groups">
      <ModelLibraryLabelGroupsTab />
    </ModelManagementPageTemplate>
  );
};
