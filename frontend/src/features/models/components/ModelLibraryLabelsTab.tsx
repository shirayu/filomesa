import { GitMerge, Trash2 } from "lucide-react";
import { useMemo, useState } from "react";
import { Trans, useTranslation } from "react-i18next";
import { IntentAlertDialog } from "@/components/ui/intent-alert-dialog";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import { useNotificationActions } from "@/hooks/useNotifications";
import { useSettingMutations } from "@/hooks/useSettingMutations";
import type { ModelLabelDefinition, UpdateModelUserMetadataRequest } from "@/types/api/types.gen";
import type { ModelLabelGroupId, ModelLabelId } from "@/types/semantic-types.gen";
import { hasModelLabelVisibleContent } from "@/utils/modelLabels";
import { useModelCatalog } from "../hooks/useModelCatalog";
import { buildLabelUsageMap } from "../hooks/useModelLibraryView";
import { ModelCatalogAlerts } from "./ModelCatalogAlerts";
import { LabelEditDialog } from "./ModelLibraryLabelEditDialog";
import { ModelLibraryLabelManager } from "./ModelLibraryLabels";
import { createLabelId, editStateToUpdate, groupEditToUpdate, normalizedName } from "./modelLibraryLabelHelpers";
import type { LabelEditState, NewGroupDraft, PendingLabelAction } from "./modelLibraryTypes";

export const ModelLibraryLabelsTab = () => {
  const { t } = useTranslation();
  const { updateModelUserMetadata } = useSettingMutations();
  const { handleError } = useApiErrorHandler("settings");
  const { notify } = useNotificationActions();
  const { viewModel, isLoading, error, refreshCatalog } = useModelCatalog();
  const [mergeSourceId, setMergeSourceId] = useState<ModelLabelId | null>(null);
  const [mergeTargetId, setMergeTargetId] = useState<ModelLabelId | null>(null);
  const [pendingLabelAction, setPendingLabelAction] = useState<PendingLabelAction | null>(null);
  const [editingLabel, setEditingLabel] = useState<ModelLabelDefinition | null>(null);
  const [newLabelName, setNewLabelName] = useState("");
  const [newLabelIcon, setNewLabelIcon] = useState("");
  const [newLabelGroupId, setNewLabelGroupId] = useState<ModelLabelGroupId | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const labelUsage = useMemo(
    () => buildLabelUsageMap(viewModel.labelDefinitions, viewModel.items),
    [viewModel.items, viewModel.labelDefinitions],
  );

  const updateAndRefresh = async (body: UpdateModelUserMetadataRequest, successMessage: string) => {
    setIsSaving(true);
    try {
      await updateModelUserMetadata(body);
      await refreshCatalog();
      notify({ kind: "user-message", level: "success", source: "settings", message: successMessage });
    } catch (error) {
      handleError(error, t("models.library.saveFailed"));
    } finally {
      setIsSaving(false);
    }
  };

  const labelNameExists = (name: string, exceptLabelId?: ModelLabelId): boolean => {
    const candidate = normalizedName(name);
    if (!candidate) return false;
    return viewModel.labelDefinitions.some(
      (label) => label.label_id !== exceptLabelId && normalizedName(label.name) === candidate,
    );
  };

  const groupNameExists = (name: string): boolean => {
    const candidate = normalizedName(name);
    if (!candidate) return false;
    return viewModel.labelGroupDefinitions.some((group) => normalizedName(group.name) === candidate);
  };

  const createLabel = () => {
    const name = newLabelName.trim();
    const icon = newLabelIcon.trim();
    if (!hasModelLabelVisibleContent({ name, icon }) || labelNameExists(name)) return;
    void updateAndRefresh(
      {
        model_label_definitions: {
          [createLabelId()]: { name, group_id: newLabelGroupId, icon: icon === "" ? null : icon },
        },
      },
      t("models.library.labels.saved"),
    );
    setNewLabelName("");
    setNewLabelIcon("");
  };

  const saveLabel = (label: ModelLabelDefinition, edit: LabelEditState, newGroupDraft: NewGroupDraft | null) => {
    if (
      !hasModelLabelVisibleContent({ name: edit.name, icon: edit.icon }) ||
      labelNameExists(edit.name, label.label_id)
    ) {
      return;
    }
    const body: UpdateModelUserMetadataRequest = {
      model_label_definitions: { [label.label_id]: editStateToUpdate(edit) },
    };
    if (newGroupDraft) {
      body.model_label_group_definitions = {
        [newGroupDraft.groupId]: groupEditToUpdate({ name: newGroupDraft.name, color: newGroupDraft.color }),
      };
    }
    void updateAndRefresh(body, t("models.library.labels.saved"));
    setEditingLabel(null);
  };

  const confirmLabelAction = () => {
    if (!pendingLabelAction) return;
    const body =
      pendingLabelAction.kind === "delete"
        ? { delete_model_label_ids: [pendingLabelAction.label.label_id] }
        : {
            merge_model_labels: [
              { source_label_ids: [pendingLabelAction.source], target_label_id: pendingLabelAction.target },
            ],
          };
    void updateAndRefresh(
      body,
      pendingLabelAction.kind === "delete" ? t("models.library.labels.deleted") : t("models.library.labels.merged"),
    );
    setPendingLabelAction(null);
    setMergeSourceId(null);
    setMergeTargetId(null);
  };

  const affectedModels = (labelIds: ModelLabelId[]) =>
    viewModel.items.filter((item) => labelIds.some((labelId) => item.annotation?.label_ids?.includes(labelId)));

  const pendingDescription = () => {
    if (!pendingLabelAction) return "";
    const labelIds =
      pendingLabelAction.kind === "delete" ? [pendingLabelAction.label.label_id] : [pendingLabelAction.source];
    const models = affectedModels(labelIds);
    const samples = models
      .slice(0, 3)
      .map((item) => item.displayName)
      .join(", ");
    const values = { count: models.length, samples: samples || t("models.library.labels.noAffectedSamples") };
    return pendingLabelAction.kind === "delete" ? (
      <Trans
        i18nKey="models.library.labels.deleteConfirmDescription"
        values={values}
        components={{ strong: <strong /> }}
      />
    ) : (
      <Trans
        i18nKey="models.library.labels.mergeConfirmDescription"
        values={values}
        components={{ strong: <strong /> }}
      />
    );
  };

  return (
    <>
      <ModelCatalogAlerts error={error} partialErrors={viewModel.partialErrors} />
      <ModelLibraryLabelManager
        catalog={{
          labels: viewModel.labelDefinitions,
          groups: viewModel.labelGroupDefinitions,
          labelUsage,
        }}
        isSaving={isSaving || isLoading}
        onCreateLabel={createLabel}
        onEditLabel={setEditingLabel}
        onPendingActionChange={setPendingLabelAction}
        createDraft={{
          newLabelName,
          newLabelIcon,
          newLabelGroupId,
          duplicateNewLabel: newLabelName.trim() !== "" && labelNameExists(newLabelName),
          onNewLabelNameChange: setNewLabelName,
          onNewLabelIconChange: setNewLabelIcon,
          onNewLabelGroupChange: setNewLabelGroupId,
        }}
        merge={{
          mergeSourceId,
          mergeTargetId,
          onMergeSourceChange: setMergeSourceId,
          onMergeTargetChange: setMergeTargetId,
        }}
      />
      <LabelEditDialog
        label={editingLabel}
        groups={viewModel.labelGroupDefinitions}
        isSaving={isSaving}
        duplicateName={(name) => editingLabel !== null && labelNameExists(name, editingLabel.label_id)}
        duplicateGroupName={groupNameExists}
        onOpenChange={(open) => {
          if (!open) setEditingLabel(null);
        }}
        onSave={saveLabel}
      />
      <IntentAlertDialog
        state={{
          open: pendingLabelAction !== null,
          onOpenChange: (open) => {
            if (!open) setPendingLabelAction(null);
          },
        }}
        content={{
          intent: pendingLabelAction?.kind === "delete" ? "destructive" : "warning",
          icon: pendingLabelAction?.kind === "delete" ? Trash2 : GitMerge,
          title:
            pendingLabelAction?.kind === "delete"
              ? t("models.library.labels.deleteConfirmTitle")
              : t("models.library.labels.mergeConfirmTitle"),
          description: pendingDescription(),
          cancelLabel: t("common.actions.cancel"),
        }}
        actions={{
          primary: {
            label:
              pendingLabelAction?.kind === "delete" ? t("common.actions.delete") : t("models.library.labels.merge"),
            variant: pendingLabelAction?.kind === "delete" ? "destructive" : "default",
            loadingLabel: t("common.states.saving"),
            loading: isSaving,
            disabled: isSaving,
            icon: pendingLabelAction?.kind === "delete" ? Trash2 : GitMerge,
            onClick: confirmLabelAction,
          },
        }}
      />
    </>
  );
};
