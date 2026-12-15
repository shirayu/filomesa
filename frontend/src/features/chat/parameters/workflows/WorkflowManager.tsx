import { useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import { useWorkflowPresets } from "@/hooks/api/useWorkflowPresets";
import { downloadBlob } from "@/lib/downloadFile";
import type { WorkflowId } from "@/types/semantic-types.gen";
import { WORKFLOW_DEFAULTS } from "@/types/workflow/contracts.gen";
import { toWorkflowMini62IdForDisplay } from "@/utils/workflowMini62Id";
import { exportWorkflows, importWorkflows } from "../../automation/importExport";
import type { WorkflowDefinition } from "../../automation/types";
import type { InvalidWorkflowRecord } from "../../automation/usecases";
import { useWorkflowPresetUpdate } from "./useWorkflowPresetUpdate";
import { WorkflowDeleteDialog } from "./WorkflowDeleteDialog";
import { WorkflowEditorDialog } from "./WorkflowEditorDialog";
import { WorkflowManagerInvalidCard } from "./WorkflowManagerInvalidCard";
import { WorkflowManagerToolbar } from "./WorkflowManagerToolbar";
import { WorkflowManagerValidCard } from "./WorkflowManagerValidCard";
import { WorkflowPresetDialog } from "./WorkflowPresetDialog";
import { WorkflowPresetUpdateConfirmationDialog } from "./WorkflowPresetUpdateConfirmationDialog";

type WorkflowManagerData = {
  workflows: readonly WorkflowDefinition[];
  invalidWorkflows?: readonly InvalidWorkflowRecord[];
};

type WorkflowManagerActions = {
  onCreateWorkflow?: (input: unknown) => Promise<WorkflowDefinition>;
  onUpdateWorkflow?: (workflowId: WorkflowId, input: unknown) => Promise<WorkflowDefinition>;
  onDeleteWorkflow?: (workflowId: WorkflowId) => Promise<void>;
  onSetWorkflowEnabled?: (workflowId: WorkflowId, enabled: boolean) => Promise<WorkflowDefinition>;
  onReloadWorkflows?: () => Promise<void>;
  getWorkflowRevision?: (workflowId: WorkflowId) => string | null;
};

type WorkflowManagerProps = {
  data: WorkflowManagerData;
  canManage: boolean;
  actions?: WorkflowManagerActions;
  workflowTabActive?: boolean;
  onOverlayOpenChange?: (overlayKey: string, open: boolean) => void;
};

type EditingWorkflow =
  | { kind: "new" }
  | { kind: "valid"; workflow: WorkflowDefinition }
  | { kind: "invalid"; workflow: InvalidWorkflowRecord };

type DialogState = { open: false } | { open: true; editing: EditingWorkflow };
type DeleteTarget = WorkflowDefinition | InvalidWorkflowRecord | null;
const compareWorkflowPriority = (left: WorkflowDefinition, right: WorkflowDefinition): number => {
  const leftPriority = left.execution_priority ?? WORKFLOW_DEFAULTS.EXECUTION_PRIORITY;
  const rightPriority = right.execution_priority ?? WORKFLOW_DEFAULTS.EXECUTION_PRIORITY;
  if (leftPriority !== rightPriority) {
    return leftPriority - rightPriority;
  }
  return left.id.localeCompare(right.id);
};

// lint: primitive-type-exempt - workflow-definition-local identifier
export const WorkflowManager = ({
  data: { workflows, invalidWorkflows = [] },
  canManage,
  actions = {},
  workflowTabActive = true,
  onOverlayOpenChange,
}: WorkflowManagerProps) => {
  const {
    onCreateWorkflow,
    onUpdateWorkflow,
    onDeleteWorkflow,
    onSetWorkflowEnabled,
    onReloadWorkflows,
    getWorkflowRevision,
  } = actions;
  const { t } = useTranslation();
  const { handleError } = useApiErrorHandler("workflow");
  const [dialog, setDialog] = useState<DialogState>({ open: false });
  const [deleteTarget, setDeleteTarget] = useState<DeleteTarget>(null);
  const [presetDialogOpen, setPresetDialogOpen] = useState(false);
  const [toolbarMenuOpen, setToolbarMenuOpen] = useState(false);
  const { data: presetData } = useWorkflowPresets({ enabled: workflowTabActive });
  const presets = presetData?.presets ?? [];
  const sortedWorkflows = useMemo(() => workflows.slice().sort(compareWorkflowPriority), [workflows]);
  const hasHandlers = !!onCreateWorkflow && !!onUpdateWorkflow && !!onDeleteWorkflow && !!onSetWorkflowEnabled;
  const isEditable = canManage && hasHandlers;
  const presetUpdate = useWorkflowPresetUpdate({ isEditable, getWorkflowRevision, onReloadWorkflows });

  const hasOpenOverlay =
    dialog.open || presetDialogOpen || toolbarMenuOpen || !!presetUpdate.confirmation || !!deleteTarget;

  useEffect(() => {
    onOverlayOpenChange?.("workflow-manager", hasOpenOverlay);
    return () => onOverlayOpenChange?.("workflow-manager", false);
  }, [hasOpenOverlay, onOverlayOpenChange]);

  const openNew = () => setDialog({ open: true, editing: { kind: "new" } });
  const openEdit = (workflow: WorkflowDefinition) => setDialog({ open: true, editing: { kind: "valid", workflow } });
  const openInvalidEdit = (workflow: InvalidWorkflowRecord) =>
    setDialog({ open: true, editing: { kind: "invalid", workflow } });
  const closeDialog = () => setDialog({ open: false });

  const handleSave = async (input: unknown) => {
    if (!isEditable || !onCreateWorkflow || !onUpdateWorkflow) return;
    if (!dialog.open || dialog.editing.kind === "new") {
      await onCreateWorkflow(input);
    } else {
      const editingId = dialog.editing.workflow.id;
      await onUpdateWorkflow(editingId, input);
    }
    closeDialog();
  };

  const handleDelete = async (workflowId: WorkflowId) => {
    if (!isEditable || !onDeleteWorkflow) return;
    try {
      await onDeleteWorkflow(workflowId);
      closeDialog();
    } catch (error) {
      handleError(error, t("chat.parameters.workflows.deleteFailed"));
    }
  };

  const handleToggleEnabled = async (workflowId: WorkflowId, enabled: boolean) => {
    if (!isEditable || !onSetWorkflowEnabled) return;
    try {
      await onSetWorkflowEnabled(workflowId, enabled);
      if (enabled && onUpdateWorkflow) {
        const workflow = workflows.find((w) => w.id === workflowId);
        if (workflow && workflow.events.length === 1 && workflow.events[0].enabled === false) {
          const updated = {
            ...workflow,
            events: [{ ...workflow.events[0], enabled: true }],
          };
          await onUpdateWorkflow(workflowId, updated);
        }
      }
    } catch (error) {
      handleError(error, t("chat.parameters.workflows.updateFailed"));
    }
  };

  // lint: primitive-type-exempt - workflow-definition-local identifier
  const handleToggleEventEnabled = async (workflowId: WorkflowId, eventId: string, enabled: boolean) => {
    if (!isEditable || !onUpdateWorkflow) return;
    const workflow = workflows.find((w) => w.id === workflowId);
    if (!workflow) return;
    try {
      const updated = {
        ...workflow,
        events: workflow.events.map((e) => (e.id === eventId ? { ...e, enabled } : e)),
      };
      await onUpdateWorkflow(workflowId, updated);
    } catch (error) {
      handleError(error, t("chat.parameters.workflows.updateFailed"));
    }
  };

  const requestDelete = (workflow: WorkflowDefinition | InvalidWorkflowRecord) => {
    if (!isEditable) return;
    setDeleteTarget(workflow);
  };

  const confirmDeleteFromSidebar = async () => {
    if (!deleteTarget) return;
    await handleDelete(deleteTarget.id);
    setDeleteTarget(null);
  };

  const handleExportAll = () => {
    try {
      const json = exportWorkflows(sortedWorkflows);
      downloadBlob(json, "workflows.json", "application/json");
    } catch (error) {
      handleError(error, t("chat.parameters.workflows.dialog.exportFailed"));
    }
  };

  const handleImportAll = async (content: string) => {
    if (!isEditable || !onCreateWorkflow || !onUpdateWorkflow) return;

    try {
      const imported = importWorkflows(content);
      const existing = new Set(workflows.map((workflow) => workflow.id));
      for (const workflow of imported) {
        if (existing.has(workflow.id)) {
          await onUpdateWorkflow(workflow.id, workflow);
          continue;
        }
        await onCreateWorkflow(workflow);
      }
    } catch (error) {
      handleError(error, t("chat.parameters.workflows.dialog.importFailed"));
    }
  };

  const deleteTargetIdForDisplay = deleteTarget ? toWorkflowMini62IdForDisplay(deleteTarget.id) : "";

  return (
    <>
      <div className="space-y-3">
        <WorkflowManagerToolbar
          isEditable={isEditable}
          onExport={handleExportAll}
          onImport={handleImportAll}
          onNew={openNew}
          onOpenPresets={() => setPresetDialogOpen(true)}
          onOverlayOpenChange={setToolbarMenuOpen}
        />
        <div className="space-y-2.5">
          {sortedWorkflows.length === 0 && invalidWorkflows.length === 0 && (
            <p className="text-xs text-muted-foreground">{t("chat.parameters.workflows.empty")}</p>
          )}
          {invalidWorkflows.map((workflow) => (
            <WorkflowManagerInvalidCard
              key={workflow.id}
              workflow={workflow}
              isEditable={isEditable}
              invalidLabel={t("chat.parameters.workflows.invalid.badge")}
              editLabel={t("chat.parameters.workflows.edit")}
              deleteLabel={t("chat.parameters.workflows.dialog.delete")}
              onEdit={openInvalidEdit}
              onDelete={requestDelete}
            />
          ))}
          {sortedWorkflows.map((workflow) => (
            <WorkflowManagerValidCard
              key={workflow.id}
              workflow={workflow}
              presetUpdate={{
                preset: presets.find((preset) => preset.preset_id === workflow.preset_origin?.preset_id) ?? null,
                isUpdating: presetUpdate.updatingWorkflowId === workflow.id,
                onUpdate: (target, preset) => void presetUpdate.requestUpdate(target, preset),
              }}
              isEditable={isEditable}
              onToggleEnabled={(workflowId, enabled) => void handleToggleEnabled(workflowId, enabled)}
              onToggleEventEnabled={(workflowId, eventId, enabled) =>
                void handleToggleEventEnabled(workflowId, eventId, enabled)
              }
              onEdit={openEdit}
              onDelete={requestDelete}
            />
          ))}
        </div>
      </div>

      {dialog.open && (
        <WorkflowEditorDialog
          open={dialog.open}
          initial={dialog.editing.kind === "valid" ? dialog.editing.workflow : null}
          initialInvalid={dialog.editing.kind === "invalid" ? dialog.editing.workflow : null}
          onSave={handleSave}
          onDelete={isEditable ? handleDelete : undefined}
          onClose={closeDialog}
        />
      )}

      <WorkflowPresetDialog
        open={presetDialogOpen}
        onOpenChange={setPresetDialogOpen}
        onImported={() => void onReloadWorkflows?.()}
        workflows={workflows}
        updatingWorkflowId={presetUpdate.updatingWorkflowId}
        canManage={isEditable}
        onUpdatePreset={(workflow, preset) => void presetUpdate.requestUpdate(workflow, preset)}
      />

      <WorkflowPresetUpdateConfirmationDialog
        confirmation={presetUpdate.confirmation}
        onOpenChange={(open) => {
          if (!open) presetUpdate.setConfirmation(null);
        }}
        onConfirm={() => {
          const confirmation = presetUpdate.confirmation;
          presetUpdate.setConfirmation(null);
          if (confirmation) {
            void presetUpdate.requestUpdate(confirmation.workflow, confirmation.preset, confirmation.fingerprint);
          }
        }}
      />

      <WorkflowDeleteDialog
        open={!!deleteTarget}
        onOpenChange={(open) => {
          if (!open) setDeleteTarget(null);
        }}
        workflowName={deleteTarget && "name" in deleteTarget ? deleteTarget.name : deleteTargetIdForDisplay}
        onConfirm={() => void confirmDeleteFromSidebar()}
      />
    </>
  );
};
