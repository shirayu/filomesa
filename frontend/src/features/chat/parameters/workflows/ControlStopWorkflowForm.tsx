import { useTranslation } from "react-i18next";

export const ControlStopWorkflowForm = () => {
  const { t } = useTranslation();

  return (
    <p className="text-xs text-muted-foreground">{t("chat.parameters.workflows.dialog.stopWorkflowDescription")}</p>
  );
};
