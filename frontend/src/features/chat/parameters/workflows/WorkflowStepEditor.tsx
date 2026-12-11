import { ArrowDown, ArrowUp, Trash2 } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectSeparator, SelectTrigger, SelectValue } from "@/components/ui/select";
import { cn } from "@/lib/utils";
import { StepParamsEditor } from "./StepParamsEditor";
import { ALL_STEP_TYPES, type StepViewModel, SUPPORTED_STEP_TYPE_SET } from "./workflowEditorViewModel";

type WorkflowStepEditorProps = {
  workflowStepTypes: readonly string[];
  stepContext: {
    step: StepViewModel;
    index: number;
    totalSteps: number;
  };
  actions: {
    onChange: (patch: Partial<Omit<StepViewModel, "_uiKey">>) => void;
    onMoveUp: () => void;
    onMoveDown: () => void;
    onRemove: () => void;
  };
};

const isImplemented = (type: string): boolean => SUPPORTED_STEP_TYPE_SET.has(type);
const STEP_TONE_CLASSES = ["bg-sky-50/50", "bg-emerald-50/50", "bg-indigo-50/50", "bg-rose-50/50"];

export const WorkflowStepEditor = ({
  workflowStepTypes,
  stepContext: { step, index, totalSteps },
  actions: { onChange, onMoveUp, onMoveDown, onRemove },
}: WorkflowStepEditorProps) => {
  const { t } = useTranslation();
  const implemented = isImplemented(step.type);
  const stepToneClass = STEP_TONE_CLASSES[index % STEP_TONE_CLASSES.length];

  return (
    <div className={cn("rounded p-3 space-y-2", implemented ? stepToneClass : "bg-amber-50/10")}>
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs text-muted-foreground font-medium">Step {index + 1}</span>
        <div className="flex gap-1">
          <Button
            type="button"
            size="icon-sm"
            variant="ghost"
            onClick={onMoveUp}
            disabled={index === 0}
            aria-label={t("chat.parameters.workflows.dialog.moveUp")}
          >
            <ArrowUp className="h-3 w-3" />
          </Button>
          <Button
            type="button"
            size="icon-sm"
            variant="ghost"
            onClick={onMoveDown}
            disabled={index === totalSteps - 1}
            aria-label={t("chat.parameters.workflows.dialog.moveDown")}
          >
            <ArrowDown className="h-3 w-3" />
          </Button>
          <Button
            type="button"
            size="icon-sm"
            variant="destructive"
            onClick={onRemove}
            aria-label={t("chat.parameters.workflows.dialog.removeStep")}
          >
            <Trash2 className="h-3 w-3" />
          </Button>
        </div>
      </div>

      <div className="flex items-start gap-3">
        <Label className="text-xs w-16 shrink-0 pt-1.5">{t("chat.parameters.workflows.dialog.stepType")}</Label>
        <div className="flex-1 space-y-1">
          <Select value={step.type} onValueChange={(v) => onChange({ type: v, paramsJson: "" })}>
            <SelectTrigger className="h-8 text-xs w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {ALL_STEP_TYPES.filter(isImplemented).map((type) => (
                <SelectItem key={type} value={type} className="text-xs">
                  {type}
                </SelectItem>
              ))}
              <SelectSeparator />
              {ALL_STEP_TYPES.filter((type) => !isImplemented(type)).map((type) => (
                <SelectItem key={type} value={type} disabled className="text-xs">
                  {type} ({t("chat.parameters.workflows.dialog.stepComingSoon")})
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          {!implemented && (
            <p className="text-xs text-amber-600">{t("chat.parameters.workflows.dialog.unknownStepsWarning")}</p>
          )}
        </div>
      </div>

      {implemented && (
        <>
          <div className="flex items-center gap-3">
            <Label className="text-xs w-16 shrink-0">{t("chat.parameters.workflows.dialog.stepId")}</Label>
            <Input
              className="h-7 text-xs flex-1"
              value={step.id ?? ""}
              onChange={(e) => onChange({ id: e.target.value || undefined })}
            />
          </div>

          <div className="flex items-start gap-3">
            <Label className="text-xs w-16 shrink-0 pt-1.5">{t("chat.parameters.workflows.dialog.stepParams")}</Label>
            <div className="flex-1">
              <StepParamsEditor
                type={step.type}
                paramsJson={step.paramsJson}
                workflowStepTypes={workflowStepTypes}
                onChange={(paramsJson) => onChange({ paramsJson })}
              />
            </div>
          </div>
        </>
      )}
    </div>
  );
};
