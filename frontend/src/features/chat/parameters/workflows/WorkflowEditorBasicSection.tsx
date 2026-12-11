import { useTranslation } from "react-i18next";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { fromWorkflowMini62Id, toWorkflowMini62IdForDisplay } from "@/utils/workflowMini62Id";
import type { WorkflowEditorViewModel } from "./workflowEditorViewModel";

interface WorkflowEditorBasicSectionProps {
  vm: WorkflowEditorViewModel;
  updateVm: (updater: (prev: WorkflowEditorViewModel) => WorkflowEditorViewModel) => void;
}

export const WorkflowEditorBasicSection = ({ vm, updateVm }: WorkflowEditorBasicSectionProps) => {
  const { t } = useTranslation();
  const workflowIdForDisplay = toWorkflowMini62IdForDisplay(vm.id);
  const workflowUuid = (() => {
    try {
      // lint: closed-contract-boundary-exempt - shared UUID/mini62 codec accepts any raw ID string, not just WorkflowId
      return fromWorkflowMini62Id(vm.id);
    } catch {
      return vm.id;
    }
  })();
  const workflowIdLabel =
    workflowIdForDisplay === workflowUuid ? workflowIdForDisplay : `${workflowIdForDisplay} (${workflowUuid})`;

  return (
    <>
      <div className="flex items-center gap-3">
        <Label className="text-xs w-20 shrink-0">{t("chat.parameters.workflows.dialog.nameLabel")}</Label>
        <Input
          className="h-8 text-xs flex-1"
          value={vm.name}
          onChange={(e) => updateVm((p) => ({ ...p, name: e.target.value }))}
        />
      </div>
      <div className="flex items-start gap-3">
        <Label className="text-xs w-20 shrink-0 pt-2">{t("chat.parameters.workflows.dialog.descriptionLabel")}</Label>
        <Textarea
          className="min-h-20 text-xs flex-1"
          value={vm.description}
          onChange={(e) => updateVm((p) => ({ ...p, description: e.target.value }))}
          placeholder={t("chat.parameters.workflows.dialog.descriptionPlaceholder")}
        />
      </div>
      <div className="flex items-center gap-3">
        <Label className="text-xs w-20 shrink-0">{t("chat.parameters.workflows.dialog.idLabel")}</Label>
        <p className="text-xs font-mono text-muted-foreground select-all">{workflowIdLabel}</p>
      </div>
    </>
  );
};
