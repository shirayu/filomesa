import { useTranslation } from "react-i18next";
import { SECTION_HEADING } from "@/components/layout/layout-tokens";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { WorkflowEditorAdvancedSection } from "./WorkflowEditorAdvancedSection";
import { WorkflowEditorBasicSection } from "./WorkflowEditorBasicSection";
import { WorkflowEditorEventCard } from "./WorkflowEditorEventCard";
import { WorkflowEditorInputsSection } from "./WorkflowEditorInputsSection";
import { addEvent, SUPPORTED_STEP_TYPE_SET, type WorkflowEditorViewModel } from "./workflowEditorViewModel";

interface WorkflowEditorFormTabProps {
  vm: WorkflowEditorViewModel;
  updateVm: (updater: (prev: WorkflowEditorViewModel) => WorkflowEditorViewModel) => void;
}

const BASIC_SECTION_CLASS = "rounded-md bg-sky-50/50 px-3 py-3 space-y-3";
const TRIGGER_CONDITION_SECTION_CLASS = "rounded-md bg-emerald-50/50 px-3 py-3 space-y-3";
const ADVANCED_SECTION_CLASS = "rounded-md bg-violet-50/50 px-3 py-3 space-y-3";

export const WorkflowEditorFormTab = ({ vm, updateVm }: WorkflowEditorFormTabProps) => {
  const { t } = useTranslation();
  const showUnknownWarning = vm.events.some((event) =>
    event.steps.some((step) => !SUPPORTED_STEP_TYPE_SET.has(step.type)),
  );

  return (
    <div className="flex-1 overflow-y-auto px-6 py-3 space-y-4">
      {showUnknownWarning && (
        <div className="rounded border border-amber-500/50 bg-amber-50/10 px-3 py-2 text-xs text-amber-600">
          {t("chat.parameters.workflows.dialog.unknownStepsWarning")}
        </div>
      )}

      <section className={BASIC_SECTION_CLASS}>
        <h4 className={SECTION_HEADING.h4.text}>{t("chat.parameters.workflows.dialog.basicSection")}</h4>
        <WorkflowEditorBasicSection vm={vm} updateVm={updateVm} />
      </section>

      <section className={TRIGGER_CONDITION_SECTION_CLASS}>
        <div className="flex items-center justify-between gap-2">
          <h4 className={SECTION_HEADING.h4.text}>{t("chat.parameters.workflows.dialog.eventsSection")}</h4>
          <Button type="button" size="sm" variant="outline" className="h-7 text-xs" onClick={() => updateVm(addEvent)}>
            {t("chat.parameters.workflows.dialog.addEvent")}
          </Button>
        </div>
        <div className="flex items-center gap-3">
          <Label className="text-xs w-20 shrink-0">{t("chat.parameters.workflows.dialog.activeLabel")}</Label>
          <Switch checked={vm.enabled} onCheckedChange={(enabled) => updateVm((p) => ({ ...p, enabled }))} />
        </div>
        <div className="space-y-3">
          {vm.events.map((event, eventIndex) => (
            <WorkflowEditorEventCard
              key={event._uiKey}
              event={event}
              eventIndex={eventIndex}
              isOnlyEvent={vm.events.length <= 1}
              updateVm={updateVm}
            />
          ))}
        </div>
      </section>

      {/* The section owns its text drafts; the key discards them only when another definition is loaded. */}
      <WorkflowEditorInputsSection key={vm._uiKey} vm={vm} updateVm={updateVm} />

      <section className={ADVANCED_SECTION_CLASS}>
        <h4 className={SECTION_HEADING.h4.text}>{t("chat.parameters.workflows.dialog.advancedSection")}</h4>
        <WorkflowEditorAdvancedSection vm={vm} updateVm={updateVm} />
      </section>
    </div>
  );
};
