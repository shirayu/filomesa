import { useTranslation } from "react-i18next";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import type { WorkflowEditorViewModel } from "./workflowEditorViewModel";

interface WorkflowEditorAdvancedSectionProps {
  vm: WorkflowEditorViewModel;
  updateVm: (updater: (prev: WorkflowEditorViewModel) => WorkflowEditorViewModel) => void;
}

export const WorkflowEditorAdvancedSection = ({ vm, updateVm }: WorkflowEditorAdvancedSectionProps) => {
  const { t } = useTranslation();

  return (
    <>
      <div className="flex items-center gap-3">
        <Label className="text-xs w-24 shrink-0">{t("chat.parameters.workflows.dialog.executionPriority")}</Label>
        <Input
          className="h-8 text-xs w-24"
          type="number"
          value={vm.executionPriority}
          onChange={(e) =>
            updateVm((p) => ({ ...p, executionPriority: Number.parseInt(e.target.value, 10) || p.executionPriority }))
          }
        />
      </div>
      <div className="flex items-center gap-3">
        <Label className="text-xs w-24 shrink-0">{t("chat.parameters.workflows.dialog.onError")}</Label>
        <Select value={vm.onError} onValueChange={(v) => updateVm((p) => ({ ...p, onError: v }))}>
          <SelectTrigger className="h-8 text-xs w-48">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="continue" className="text-xs">
              {t("chat.parameters.workflows.dialog.onErrorContinue")}
            </SelectItem>
            <SelectItem value="stop_workflow" className="text-xs">
              {t("chat.parameters.workflows.dialog.onErrorStopWorkflow")}
            </SelectItem>
            <SelectItem value="fail" className="text-xs">
              {t("chat.parameters.workflows.dialog.onErrorFail")}
            </SelectItem>
          </SelectContent>
        </Select>
      </div>
    </>
  );
};
