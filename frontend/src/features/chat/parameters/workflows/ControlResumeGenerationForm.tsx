import { useTranslation } from "react-i18next";

export const ControlResumeGenerationForm = () => {
  const { t } = useTranslation();

  return (
    <div className="space-y-1">
      <p className="text-xs text-muted-foreground">
        {t("chat.parameters.workflows.dialog.resumeGenerationDescription")}
      </p>
      <p className="text-xs text-muted-foreground/70">
        {t("chat.parameters.workflows.dialog.resumeGenerationReentryHint")}
      </p>
    </div>
  );
};
