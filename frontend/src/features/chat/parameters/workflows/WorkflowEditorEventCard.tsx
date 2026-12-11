import { Trash2 } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import type { RuleGroupType } from "react-querybuilder";
import { QueryBuilder } from "react-querybuilder";
import { SECTION_HEADING } from "@/components/layout/layout-tokens";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { WORKFLOW_STEP_TYPE, WORKFLOW_TRIGGER_TYPE } from "@/types/workflow/contracts.gen";
import { RQB_CONTROL_ELEMENTS, resolveWhenFields } from "./WorkflowQueryBuilderControls";
import { WorkflowStepEditor } from "./WorkflowStepEditor";
import { WorkflowTriggerField } from "./WorkflowTriggerField";
import { WHEN_RQB_OPERATORS } from "./whenConverter";
import {
  addStep,
  type EventViewModel,
  moveStepDown,
  moveStepUp,
  removeEvent,
  removeStep,
  SUPPORTED_STEP_TYPE_SET,
  updateEvent,
  updateStep,
  type WorkflowEditorViewModel,
} from "./workflowEditorViewModel";

const SUPPORTED_STEP_TYPES_SORTED = Array.from(SUPPORTED_STEP_TYPE_SET).sort();

const STEPS_SECTION_CLASS = "rounded-md bg-amber-50/50 px-3 py-3 space-y-3";

interface WorkflowEditorEventCardProps {
  event: EventViewModel;
  eventIndex: number;
  isOnlyEvent: boolean;
  updateVm: (updater: (prev: WorkflowEditorViewModel) => WorkflowEditorViewModel) => void;
}

export const WorkflowEditorEventCard = ({ event, eventIndex, isOnlyEvent, updateVm }: WorkflowEditorEventCardProps) => {
  const { t } = useTranslation();
  const [addStepValue, setAddStepValue] = useState("");

  const workflowStepTypes = event.steps.map((step) => step.type);
  const showStreamGuardHint =
    event.trigger === WORKFLOW_TRIGGER_TYPE.CHAT_STREAM_CHUNK_RECEIVED &&
    workflowStepTypes.some(
      (stepType) =>
        stepType === WORKFLOW_STEP_TYPE.CONTROL_PAUSE_GENERATION ||
        stepType === WORKFLOW_STEP_TYPE.CONTROL_RESUME_GENERATION,
    );
  const whenFields = resolveWhenFields(event.trigger);
  const defaultWhenField = whenFields[0]?.name ?? "event.chat.selected_model";

  return (
    <div
      className={`rounded-md border border-border/70 bg-background/60 p-3 space-y-3 ${event.enabled ? "" : "opacity-60"}`}
    >
      <div className="flex items-center justify-between gap-2">
        <h5 className="text-xs font-semibold text-muted-foreground">
          {t("chat.parameters.workflows.dialog.eventLabel", { number: eventIndex + 1 })}
        </h5>
        <div className="flex items-center gap-2">
          <Switch
            checked={event.enabled}
            onCheckedChange={(enabled) => updateVm((p) => updateEvent(p, event._uiKey, { enabled }))}
          />
          <Button
            type="button"
            size="icon"
            variant="destructive"
            disabled={isOnlyEvent}
            onClick={() => updateVm((p) => removeEvent(p, event._uiKey))}
            aria-label={t("chat.parameters.workflows.dialog.removeEvent")}
          >
            <Trash2 className="h-3 w-3" />
          </Button>
        </div>
      </div>

      <div className="flex items-center gap-3">
        <Label className="text-xs w-20 shrink-0">{t("chat.parameters.workflows.dialog.eventId")}</Label>
        <Input
          className="h-8 text-xs flex-1"
          value={event.id}
          onChange={(e) => updateVm((p) => updateEvent(p, event._uiKey, { id: e.target.value }))}
        />
      </div>

      <WorkflowTriggerField
        trigger={event.trigger}
        showStreamGuardHint={showStreamGuardHint}
        onChange={(trigger) => updateVm((p) => updateEvent(p, event._uiKey, { trigger }))}
      />

      <div className="flex items-center gap-3">
        <Label className="text-xs w-20 shrink-0">{t("chat.parameters.workflows.dialog.whenLabel")}</Label>
        <Switch
          checked={event.whenQuery.rules.length > 0}
          onCheckedChange={(on) =>
            updateVm((p) =>
              updateEvent(p, event._uiKey, {
                whenQuery: on
                  ? { combinator: "and", rules: [{ field: defaultWhenField, operator: "=", value: "" }] }
                  : { combinator: "and", rules: [] },
              }),
            )
          }
        />
      </div>
      {event.whenQuery.rules.length > 0 && (
        <div className="rounded border border-border/70 p-2 text-xs">
          <QueryBuilder
            query={event.whenQuery}
            onQueryChange={(q: RuleGroupType) => updateVm((p) => updateEvent(p, event._uiKey, { whenQuery: q }))}
            fields={whenFields}
            operators={WHEN_RQB_OPERATORS}
            showNotToggle={false}
            resetOnFieldChange={false}
            resetOnOperatorChange={false}
            controlElements={RQB_CONTROL_ELEMENTS}
          />
        </div>
      )}

      <div className="flex items-center gap-3">
        <Label className="text-xs w-20 shrink-0">{t("chat.parameters.workflows.dialog.onError")}</Label>
        <Select
          value={event.onError || "inherit"}
          onValueChange={(v) => updateVm((p) => updateEvent(p, event._uiKey, { onError: v === "inherit" ? "" : v }))}
        >
          <SelectTrigger className="h-8 text-xs w-48">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="inherit" className="text-xs">
              {t("chat.parameters.workflows.dialog.onErrorInherit")}
            </SelectItem>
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

      <section className={STEPS_SECTION_CLASS}>
        <h4 className={SECTION_HEADING.h4.text}>{t("chat.parameters.workflows.dialog.stepsSection")}</h4>
        <div className="space-y-2">
          {event.steps.map((step, index) => (
            <WorkflowStepEditor
              key={step._uiKey}
              workflowStepTypes={workflowStepTypes}
              stepContext={{ step, index, totalSteps: event.steps.length }}
              actions={{
                onChange: (patch) => updateVm((p) => updateStep(p, event._uiKey, step._uiKey, patch)),
                onMoveUp: () => updateVm((p) => moveStepUp(p, event._uiKey, step._uiKey)),
                onMoveDown: () => updateVm((p) => moveStepDown(p, event._uiKey, step._uiKey)),
                onRemove: () => updateVm((p) => removeStep(p, event._uiKey, step._uiKey)),
              }}
            />
          ))}
        </div>
        <Select
          value={addStepValue}
          onValueChange={(v) => {
            updateVm((p) => addStep(p, event._uiKey, v));
            setAddStepValue("");
          }}
        >
          <SelectTrigger className="h-8 text-xs w-56" aria-label={t("chat.parameters.workflows.dialog.addStep")}>
            <SelectValue placeholder={`${t("chat.parameters.workflows.dialog.addStep")} ...`} />
          </SelectTrigger>
          <SelectContent>
            {SUPPORTED_STEP_TYPES_SORTED.map((type) => (
              <SelectItem key={type} value={type} className="text-xs">
                {type}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </section>
    </div>
  );
};
