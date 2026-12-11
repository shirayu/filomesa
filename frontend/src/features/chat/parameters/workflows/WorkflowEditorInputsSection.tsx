import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { parseWorkflowInputs } from "../../automation/inputValidation";
import type { WorkflowDefinition } from "../../automation/types";
import type { WorkflowEditorViewModel } from "./workflowEditorViewModel";

interface WorkflowEditorInputsSectionProps {
  vm: WorkflowEditorViewModel;
  updateVm: (updater: (prev: WorkflowEditorViewModel) => WorkflowEditorViewModel) => void;
}

const formatInputs = (inputs: WorkflowDefinition["inputs"]): string => JSON.stringify(inputs ?? {}, null, 2);

export const WorkflowEditorInputsSection = ({ vm, updateVm }: WorkflowEditorInputsSectionProps) => {
  const { t } = useTranslation();
  const [inputsJson, setInputsJson] = useState(() => formatInputs(vm.inputs));
  const [inputsError, setInputsError] = useState<string | null>(null);
  const [modelIdAliases, setModelIdAliases] = useState((vm.composer_visibility?.model_id_contains ?? []).join("\n"));

  useEffect(() => setInputsJson(formatInputs(vm.inputs)), [vm.inputs]);
  useEffect(() => {
    setModelIdAliases((vm.composer_visibility?.model_id_contains ?? []).join("\n"));
  }, [vm.composer_visibility]);

  const changeInputs = (value: string) => {
    setInputsJson(value);
    try {
      const parsed: unknown = JSON.parse(value);
      if (parsed === null || typeof parsed !== "object" || Array.isArray(parsed)) {
        throw new Error(t("chat.parameters.workflows.dialog.inputsObjectRequired"));
      }
      const inputRecord = parseWorkflowInputs(parsed) ?? {};
      updateVm((previous) => ({
        ...previous,
        inputs: Object.keys(inputRecord).length > 0 ? inputRecord : undefined,
        inputDeclarationsValid: true,
      }));
      setInputsError(null);
    } catch (error) {
      updateVm((previous) => ({ ...previous, inputDeclarationsValid: false }));
      setInputsError(error instanceof Error ? error.message : String(error));
    }
  };

  const updateModelIdAliases = (value: string) => {
    setModelIdAliases(value);
    const aliases = value
      .replaceAll("\r", "")
      .split("\n")
      .map((alias) => alias.trim())
      .filter(Boolean);
    updateVm((previous) => ({
      ...previous,
      composer_visibility: aliases.length > 0 ? { model_id_contains: aliases } : undefined,
    }));
  };

  return (
    <section className="rounded-md bg-indigo-50/50 px-3 py-3 space-y-3">
      <h4 className="text-sm font-semibold">{t("chat.parameters.workflows.dialog.inputsSection")}</h4>
      <p className="text-xs text-muted-foreground">{t("chat.parameters.workflows.dialog.inputsHelp")}</p>
      <div className="space-y-1.5">
        <Label htmlFor="workflow-inputs-json" className="text-xs">
          {t("chat.parameters.workflows.dialog.inputDeclarations")}
        </Label>
        <Textarea
          id="workflow-inputs-json"
          value={inputsJson}
          onChange={(event) => changeInputs(event.currentTarget.value)}
          aria-invalid={inputsError !== null}
          className="min-h-40 font-mono text-xs"
          spellCheck={false}
        />
        {inputsError ? (
          <p role="alert" className="text-xs text-destructive">
            {inputsError}
          </p>
        ) : null}
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="workflow-composer-model-id-aliases" className="text-xs">
          {t("chat.parameters.workflows.dialog.composerModelIdAliases")}
        </Label>
        <Textarea
          id="workflow-composer-model-id-aliases"
          value={modelIdAliases}
          onChange={(event) => updateModelIdAliases(event.currentTarget.value)}
          placeholder={t("chat.parameters.workflows.dialog.composerModelIdAliasesPlaceholder")}
          className="min-h-16 font-mono text-xs"
          spellCheck={false}
        />
        <p className="text-xs text-muted-foreground">
          {t("chat.parameters.workflows.dialog.composerModelIdAliasesHelp")}
        </p>
      </div>
    </section>
  );
};
