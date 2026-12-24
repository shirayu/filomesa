import { useCallback, useState } from "react";
import { useTranslation } from "react-i18next";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import { useAdjustStateOnChange } from "@/hooks/useAdjustStateOnChange";
import { downloadBlob } from "@/lib/downloadFile";
import { CLIENT_ERROR_CODE, ClientCodedError } from "@/types/errors";
import type { WorkflowId } from "@/types/semantic-types.gen";
import type { TranslationFunction } from "@/types/translation";
import { exportWorkflow, importWorkflow } from "../../automation/importExport";
import type { WorkflowDefinition } from "../../automation/types";
import type { InvalidWorkflowRecord } from "../../automation/usecases";
import { isRuleGroupSerializableToJsonLogic } from "./whenConverter";
import type { WorkflowEditorValidationIssue } from "./workflowEditorValidation";
import { validateWorkflowDefinitionForEditor } from "./workflowEditorValidation";
import {
  createEmptyViewModel,
  definitionToViewModel,
  viewModelToDefinitionInput,
  type WorkflowEditorViewModel,
} from "./workflowEditorViewModel";

const serializeWorkflow = (value: WorkflowDefinition): string => exportWorkflow(value);
const stringifyWorkflow = (value: unknown): string => JSON.stringify(value, null, 2);
const viewModelToWorkflowDefinition = (value: WorkflowEditorViewModel): WorkflowDefinition =>
  importWorkflow(JSON.stringify(viewModelToDefinitionInput(value)));
const formatValidationIssue = (issue: WorkflowEditorValidationIssue, t: TranslationFunction): string => {
  const stepNumber = issue.code === "guard_max_runs_required" ? undefined : issue.stepIndex + 1;
  const eventNumber = issue.eventIndex + 1;
  switch (issue.code) {
    case "guard_max_runs_required":
      return t("chat.parameters.workflows.dialog.validation.guardMaxRunsRequired", { eventNumber });
    case "guard_max_runs_positive":
      return t("chat.parameters.workflows.dialog.validation.guardMaxRunsPositive", { eventNumber, stepNumber });
    case "llm_task_model_required":
      return t("chat.parameters.workflows.dialog.validation.llmTaskModelRequired", { eventNumber, stepNumber });
    case "llm_task_prompt_required":
      return t("chat.parameters.workflows.dialog.validation.llmTaskPromptRequired", { eventNumber, stepNumber });
    case "transform_text_operations_required":
      return t("chat.parameters.workflows.dialog.validation.transformTextOperationsRequired", {
        eventNumber,
        stepNumber,
      });
  }
};
const serializeDraftWorkflow = (value: unknown): string => {
  try {
    return serializeWorkflow(importWorkflow(JSON.stringify(value)));
  } catch {
    return stringifyWorkflow(value);
  }
};

export const useWorkflowEditor = (
  open: boolean,
  initial: WorkflowDefinition | null,
  initialInvalid: InvalidWorkflowRecord | null,
  onSave: (input: unknown) => Promise<void>,
  onDelete: ((workflowId: WorkflowId) => Promise<void>) | undefined,
  onClose: () => void,
) => {
  const { t } = useTranslation();
  const { handleError } = useApiErrorHandler("workflow");

  const [vm, setVm] = useState<WorkflowEditorViewModel>(() =>
    initial ? definitionToViewModel(initial) : createEmptyViewModel(),
  );
  const [jsonValue, setJsonValue] = useState(
    () => initialInvalid?.raw_workflow_json ?? serializeDraftWorkflow(viewModelToDefinitionInput(vm)),
  );
  const [activeTab, setActiveTab] = useState<"form" | "json">(initialInvalid ? "json" : "form");
  const [showUnsaved, setShowUnsaved] = useState(false);
  const [showDeleteConfirm, setShowDeleteConfirm] = useState(false);
  const [validationErrors, setValidationErrors] = useState<string[]>([]);
  // Track original JSON for dirty comparison (avoids false-positives from QueryBuilder mount events)
  const [originalJson, setOriginalJson] = useState(() => jsonValue);

  const isDirty = jsonValue !== originalJson;

  const resetDraft = () => {
    if (!open) return;
    const nextVm = initial ? definitionToViewModel(initial) : createEmptyViewModel();
    const nextJson = initialInvalid?.raw_workflow_json ?? serializeDraftWorkflow(viewModelToDefinitionInput(nextVm));
    setVm(nextVm);
    setJsonValue(nextJson);
    setOriginalJson(nextJson);
    setActiveTab(initialInvalid ? "json" : "form");
    setValidationErrors([]);
  };
  useAdjustStateOnChange(open, resetDraft);
  useAdjustStateOnChange(initial, resetDraft);
  useAdjustStateOnChange(initialInvalid, resetDraft);

  const updateVm = useCallback((updater: (prev: WorkflowEditorViewModel) => WorkflowEditorViewModel) => {
    setVm((prev) => {
      const next = updater(prev);
      setJsonValue(serializeDraftWorkflow(viewModelToDefinitionInput(next)));
      setValidationErrors([]);
      return next;
    });
  }, []);

  // biome-ignore lint/complexity/noExcessiveCognitiveComplexity: form/json boundary validates both directional conversions here.
  const handleTabChange = (tab: string) => {
    if (tab === "json") {
      const firstInvalidEventIndex = vm.events.findIndex(
        (event) => !isRuleGroupSerializableToJsonLogic(event.whenQuery),
      );
      if (firstInvalidEventIndex !== -1) {
        handleError(
          new ClientCodedError(CLIENT_ERROR_CODE.WORKFLOW_CONDITION_INVALID, undefined, {
            eventCount: vm.events.length,
            firstInvalidEventIndex,
          }),
          t("chat.parameters.workflows.saveFailed"),
          undefined,
          "client-coded",
        );
        return;
      }
      try {
        setJsonValue(serializeDraftWorkflow(viewModelToDefinitionInput(vm)));
        setValidationErrors([]);
      } catch (error) {
        handleError(error, t("chat.parameters.workflows.saveFailed"));
      }
    } else if (tab === "form" && !initialInvalid) {
      try {
        setVm(definitionToViewModel(importWorkflow(jsonValue)));
        setValidationErrors([]);
      } catch {
        // Keep current form if JSON is invalid
      }
    }
    if (tab === "form" || tab === "json") setActiveTab(tab);
  };

  const handleSave = async () => {
    try {
      if (activeTab === "form" && !vm.inputDeclarationsValid) {
        setValidationErrors([t("chat.parameters.workflows.dialog.inputsJsonInvalid")]);
        return;
      }
      const input: WorkflowDefinition =
        activeTab === "json"
          ? importWorkflow(jsonValue)
          : (() => {
              const firstInvalidEventIndex = vm.events.findIndex(
                (event) => !isRuleGroupSerializableToJsonLogic(event.whenQuery),
              );
              if (firstInvalidEventIndex !== -1) {
                throw new ClientCodedError(CLIENT_ERROR_CODE.WORKFLOW_CONDITION_INVALID, undefined, {
                  eventCount: vm.events.length,
                  firstInvalidEventIndex,
                });
              }
              return viewModelToWorkflowDefinition(vm);
            })();
      const nextValidationErrors = validateWorkflowDefinitionForEditor(input).map((issue) =>
        formatValidationIssue(issue, t),
      );
      if (nextValidationErrors.length > 0) {
        setValidationErrors(nextValidationErrors);
        return;
      }
      await onSave(input);
      setOriginalJson(serializeWorkflow(input));
      setValidationErrors([]);
    } catch (error) {
      const optIn = error instanceof ClientCodedError ? "client-coded" : undefined;
      handleError(error, t("chat.parameters.workflows.saveFailed"), undefined, optIn);
    }
  };

  const handleDelete = () => {
    if ((initial || initialInvalid) && onDelete) setShowDeleteConfirm(true);
  };

  const confirmDelete = async () => {
    const workflowId = initial?.id ?? initialInvalid?.id;
    if (!workflowId || !onDelete) return;
    try {
      await onDelete(workflowId);
    } catch (error) {
      handleError(error, t("chat.parameters.workflows.deleteFailed"));
    }
  };

  const handleClose = () => (isDirty ? setShowUnsaved(true) : onClose());

  const handleExport = (workflowId: WorkflowId | string, activeTabValue: "form" | "json") => {
    try {
      const source = activeTabValue === "form" ? viewModelToWorkflowDefinition(vm) : importWorkflow(jsonValue);
      const json = exportWorkflow(source);
      downloadBlob(json, `workflow-${workflowId}.json`, "application/json");
    } catch (error) {
      handleError(error, t("chat.parameters.workflows.dialog.exportFailed"));
    }
  };

  const handleImportFile = (content: string) => {
    try {
      const nextVm = definitionToViewModel(importWorkflow(content));
      setVm(nextVm);
      setJsonValue(serializeDraftWorkflow(viewModelToDefinitionInput(nextVm)));
      setActiveTab("form");
      setValidationErrors([]);
    } catch (error) {
      handleError(error, t("chat.parameters.workflows.dialog.importFailed"));
    }
  };

  return {
    vm,
    jsonValue,
    setJsonValue,
    activeTab,
    updateVm,
    handleTabChange,
    handleSave,
    handleDelete,
    confirmDelete,
    handleClose,
    handleExport,
    handleImportFile,
    showUnsaved,
    setShowUnsaved,
    showDeleteConfirm,
    setShowDeleteConfirm,
    validationErrors,
  };
};
