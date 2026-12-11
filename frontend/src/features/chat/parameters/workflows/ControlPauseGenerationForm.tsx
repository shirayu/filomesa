import { useTranslation } from "react-i18next";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { WORKFLOW_STEP_TYPE } from "@/types/workflow/contracts.gen";

interface Props {
  workflowStepTypes?: readonly string[];
}

export const ControlPauseGenerationForm = ({ workflowStepTypes = [] }: Props) => {
  const { t } = useTranslation();
  const hasGuard = workflowStepTypes.includes(WORKFLOW_STEP_TYPE.GUARD_MAX_RUNS);

  return (
    <div className="space-y-2">
      <p className="text-xs text-muted-foreground">
        {t("chat.parameters.workflows.dialog.pauseGenerationDescription")}
      </p>
      <p className="text-xs text-muted-foreground/70">
        {t("chat.parameters.workflows.dialog.pauseGenerationGuardHint")}
      </p>
      {!hasGuard && (
        <Alert variant="destructive" className="py-2">
          <AlertDescription className="text-xs">
            {t("chat.parameters.workflows.dialog.validation.guardMaxRunsRequired")}
          </AlertDescription>
        </Alert>
      )}
    </div>
  );
};
