import { RotateCcw, SlidersHorizontal } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { SURFACE_LAYOUT } from "@/components/layout/layout-tokens";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import type { WorkflowId } from "@/types/semantic-types.gen";
import { resolveWorkflowInputValues } from "../../automation/inputValues";
import type { JsonObject, JsonValue, WorkflowDefinition } from "../../automation/types";
import { getEffectiveWorkflowEnabled, isWorkflowVisibleForComposer } from "../../automation/workflowComposerVisibility";
import { WorkflowRowsEditor } from "./WorkflowRowsEditor";

type WorkflowComposerChipsProps = {
  workflows: readonly WorkflowDefinition[];
  selectedModel: string | null;
  overrides: Record<string, { enabled?: boolean; inputs?: JsonObject }>;
  onSetEnabled: (workflowId: WorkflowId, enabled: boolean) => void;
  onSetInput: (workflowId: WorkflowId, name: string, value: JsonValue) => void;
  onReset: (workflowId: WorkflowId) => void;
};

export const WorkflowComposerChips = ({
  workflows,
  selectedModel,
  overrides,
  onSetEnabled,
  onSetInput,
  onReset,
}: WorkflowComposerChipsProps) => {
  const { t } = useTranslation();
  const visibleWorkflows = workflows.filter((workflow) => isWorkflowVisibleForComposer(workflow, selectedModel));
  if (visibleWorkflows.length === 0) return null;

  return (
    <fieldset className="flex min-w-0 flex-wrap gap-1.5">
      <legend className="sr-only">{t("chat.workflowComposer.title")}</legend>
      {visibleWorkflows.map((workflow) => (
        <WorkflowChip
          key={workflow.id}
          workflow={workflow}
          override={overrides[workflow.id]}
          onSetEnabled={onSetEnabled}
          onSetInput={onSetInput}
          onReset={onReset}
        />
      ))}
    </fieldset>
  );
};

const WorkflowChip = ({
  workflow,
  override,
  onSetEnabled,
  onSetInput,
  onReset,
}: Omit<WorkflowComposerChipsProps, "workflows" | "selectedModel" | "overrides"> & {
  workflow: WorkflowDefinition;
  override?: { enabled?: boolean; inputs?: JsonObject };
}) => {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const effectiveEnabled = getEffectiveWorkflowEnabled(
    workflow.persistedEnabled ?? workflow.enabled,
    override?.enabled,
  );
  const inputValues = resolveWorkflowInputValues(workflow, override?.inputs ?? {});
  const changed = Object.entries(override?.inputs ?? {}).some(
    ([name, value]) => value !== workflow.inputs?.[name]?.default,
  );
  const hasOverride = override?.enabled !== undefined || changed;

  return (
    <div className="inline-flex min-w-0 items-center gap-1 rounded-full border border-input bg-background p-1">
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger asChild>
          <Button type="button" variant="ghost" size="sm" className="h-7 max-w-full gap-1.5 rounded-full">
            <SlidersHorizontal className="size-3.5" />
            <span className="max-w-44 truncate">{workflow.name}</span>
            {hasOverride ? <span className="sr-only">{t("chat.workflowComposer.changed")}</span> : null}
          </Button>
        </PopoverTrigger>
        <PopoverContent
          align="start"
          className="max-h-[min(70vh,36rem)] w-[min(30rem,calc(100vw-2rem))] overflow-y-auto p-5"
        >
          <div className="space-y-4">
            <div className="border-b border-border/60 pb-4 pr-7">
              <div className="min-w-0">
                <h3 className="truncate text-base font-semibold leading-5">{workflow.name}</h3>
                {workflow.description ? (
                  <p className="mt-1.5 text-sm leading-5 text-muted-foreground">{workflow.description}</p>
                ) : null}
              </div>
            </div>
            {workflow.inputs && Object.keys(workflow.inputs).length > 0 ? (
              <WorkflowInputsEditor
                workflowId={workflow.id}
                inputs={workflow.inputs}
                inputValues={inputValues}
                rawInputValues={override?.inputs ?? {}}
                onSetInput={onSetInput}
              />
            ) : null}
            <div className="flex justify-end border-t border-border/60 pt-3">
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={() => onReset(workflow.id)}
                disabled={!hasOverride}
              >
                <RotateCcw className="size-3.5" />
                {t("chat.workflowComposer.reset")}
              </Button>
            </div>
          </div>
        </PopoverContent>
      </Popover>
      <Switch
        size="sm"
        aria-label={t("chat.workflowComposer.toggle", { name: workflow.name })}
        checked={effectiveEnabled}
        onCheckedChange={(enabled) => onSetEnabled(workflow.id, enabled)}
      />
    </div>
  );
};

type WorkflowInputs = NonNullable<WorkflowDefinition["inputs"]>;

const WorkflowInputsEditor = ({
  workflowId,
  inputs,
  inputValues,
  rawInputValues,
  onSetInput,
}: {
  workflowId: WorkflowId;
  inputs: WorkflowInputs;
  inputValues: JsonObject;
  rawInputValues: JsonObject;
  onSetInput: (workflowId: WorkflowId, name: string, value: JsonValue) => void;
}) => (
  <div className="space-y-4">
    {Object.entries(inputs).map(([name, definition]) =>
      renderWorkflowInput({ workflowId, name, definition, inputValues, rawInputValues, onSetInput }),
    )}
  </div>
);

const renderWorkflowInput = ({
  workflowId,
  name,
  definition,
  inputValues,
  rawInputValues,
  onSetInput,
}: {
  workflowId: WorkflowId;
  name: string;
  definition: WorkflowInputs[string];
  inputValues: JsonObject;
  rawInputValues: JsonObject;
  onSetInput: (workflowId: WorkflowId, name: string, value: JsonValue) => void;
}) => {
  const visible = !definition.visible_if || inputValues[definition.visible_if.input] === definition.visible_if.equals;
  if (!visible) return null;
  const id = `workflow-input-${workflowId}-${name}`;
  if (definition.type === "rows") {
    const rawValue = rawInputValues[name];
    return (
      <WorkflowRowsEditor
        key={name}
        id={id}
        label={definition.label}
        columns={definition.columns}
        rows={Array.isArray(rawValue) ? rawValue : definition.default}
        onConfirm={(value) => onSetInput(workflowId, name, value)}
      />
    );
  }
  if (definition.type === "boolean") {
    return (
      <div key={name} className="flex items-center justify-between gap-3 text-sm">
        <span className={SURFACE_LAYOUT.settingsField.formKey}>{definition.label}</span>
        <Switch
          aria-label={definition.label}
          checked={inputValues[name] === true}
          onCheckedChange={(value) => onSetInput(workflowId, name, value)}
        />
      </div>
    );
  }
  const value = typeof inputValues[name] === "string" ? inputValues[name] : definition.default;
  const valueClassName = inputValues[name] !== definition.default ? "border-primary/30 bg-primary/5" : "bg-background";
  const selectedOptionIndex =
    definition.type === "select"
      ? Math.max(
          0,
          definition.options.findIndex((option) => option.value === value),
        )
      : 0;
  return (
    <div key={name} className="space-y-1.5">
      <Label htmlFor={id} className={SURFACE_LAYOUT.settingsField.formKey}>
        {definition.label}
      </Label>
      {definition.type === "select" ? (
        <Select
          value={String(selectedOptionIndex)}
          onValueChange={(nextIndex) => {
            const option = definition.options[Number(nextIndex)];
            if (option) onSetInput(workflowId, name, option.value);
          }}
        >
          <SelectTrigger id={id} className={valueClassName}>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {definition.options.map((option, index) => (
              <SelectItem key={option.value} value={String(index)}>
                {option.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      ) : definition.type === "textarea" ? (
        <Textarea
          id={id}
          className={valueClassName}
          value={value}
          maxLength={definition.max_length}
          onChange={(event) => onSetInput(workflowId, name, event.currentTarget.value)}
        />
      ) : (
        <Input
          id={id}
          className={valueClassName}
          value={value}
          maxLength={definition.max_length}
          onChange={(event) => onSetInput(workflowId, name, event.currentTarget.value)}
        />
      )}
    </div>
  );
};
