import { Trash2 } from "lucide-react";
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { IntentAlertDialog } from "@/components/ui/intent-alert-dialog";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import { useAdjustStateOnChange } from "@/hooks/useAdjustStateOnChange";
import { useNotificationActions } from "@/hooks/useNotifications";
import { useSettingMutations } from "@/hooks/useSettingMutations";
import type {
  ModelLabelDefinition,
  ModelLabelGroupDefinition,
  UpdateModelUserMetadataRequest,
} from "@/types/api/types.gen";
import type { ModelLabelGroupId } from "@/types/semantic-types.gen";
import { useModelCatalog } from "../hooks/useModelCatalog";
import { ModelCatalogAlerts } from "./ModelCatalogAlerts";
import { ModelLibraryLabelGroupsSection } from "./ModelLibraryLabelGroupsSection";
import {
  createLabelGroupId,
  DEFAULT_GROUP_COLORS,
  groupEditToUpdate,
  normalizedName,
} from "./modelLibraryLabelHelpers";
import type { LabelGroupEditState } from "./modelLibraryTypes";

export const ModelLibraryLabelGroupsTab = () => {
  const { t } = useTranslation();
  const { updateModelUserMetadata } = useSettingMutations();
  const { handleError } = useApiErrorHandler("settings");
  const { notify } = useNotificationActions();
  const { viewModel, isLoading, error, refreshCatalog } = useModelCatalog();
  const [pendingDeleteGroup, setPendingDeleteGroup] = useState<ModelLabelGroupDefinition | null>(null);
  const [newGroupEdit, setNewGroupEdit] = useState<LabelGroupEditState>({
    name: "",
    color: DEFAULT_GROUP_COLORS[viewModel.labelGroupDefinitions.length % DEFAULT_GROUP_COLORS.length],
  });
  const [groupEdits, setGroupEdits] = useState<Record<string, LabelGroupEditState>>({});
  const [isSaving, setIsSaving] = useState(false);

  const labelsByGroup = useMemo(() => {
    const map = new Map<ModelLabelGroupId, ModelLabelDefinition[]>();
    for (const label of viewModel.labelDefinitions) {
      if (label.group_id) {
        map.set(label.group_id, [...(map.get(label.group_id) ?? []), label]);
      }
    }
    return map;
  }, [viewModel.labelDefinitions]);

  const suggestGroupColor = () => {
    if (newGroupEdit.name.trim() !== "") return;
    setNewGroupEdit((current) => ({
      ...current,
      color: DEFAULT_GROUP_COLORS[viewModel.labelGroupDefinitions.length % DEFAULT_GROUP_COLORS.length],
    }));
  };
  useAdjustStateOnChange(newGroupEdit.name, suggestGroupColor);
  useAdjustStateOnChange(viewModel.labelGroupDefinitions.length, suggestGroupColor);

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

  const groupNameExists = (name: string, exceptGroupId?: ModelLabelGroupId): boolean => {
    const candidate = normalizedName(name);
    if (!candidate) return false;
    return viewModel.labelGroupDefinitions.some(
      (group) => group.group_id !== exceptGroupId && normalizedName(group.name) === candidate,
    );
  };

  const createGroup = () => {
    const name = newGroupEdit.name.trim();
    if (!name || groupNameExists(name)) return;
    void updateAndRefresh(
      { model_label_group_definitions: { [createLabelGroupId()]: groupEditToUpdate(newGroupEdit) } },
      t("models.library.labels.groupSaved"),
    );
    setNewGroupEdit({
      name: "",
      color: DEFAULT_GROUP_COLORS[viewModel.labelGroupDefinitions.length % DEFAULT_GROUP_COLORS.length],
    });
  };

  const saveGroup = (group: ModelLabelGroupDefinition) => {
    const edit = groupEdits[group.group_id] ?? { name: group.name, color: group.color ?? DEFAULT_GROUP_COLORS[0] };
    if (groupNameExists(edit.name, group.group_id)) return;
    void updateAndRefresh(
      { model_label_group_definitions: { [group.group_id]: groupEditToUpdate(edit) } },
      t("models.library.labels.groupSaved"),
    );
  };

  const confirmDeleteGroup = () => {
    if (!pendingDeleteGroup) return;
    void updateAndRefresh(
      { delete_model_label_group_ids: [pendingDeleteGroup.group_id] },
      t("models.library.labels.groupDeleted"),
    );
    setPendingDeleteGroup(null);
  };

  return (
    <>
      <ModelCatalogAlerts error={error} partialErrors={viewModel.partialErrors} />
      <ModelLibraryLabelGroupsSection
        labelsByGroup={labelsByGroup}
        groups={viewModel.labelGroupDefinitions}
        isSaving={isSaving || isLoading}
        onPendingActionChange={(action) => setPendingDeleteGroup(action.group)}
        createDraft={{
          newGroupEdit,
          duplicateNewGroup: newGroupEdit.name.trim() !== "" && groupNameExists(newGroupEdit.name),
          onNewGroupEditChange: setNewGroupEdit,
          onCreateGroup: createGroup,
        }}
        rowEditing={{
          groupEdits,
          duplicateGroupName: (groupId, name) => name.trim() !== "" && groupNameExists(name, groupId),
          onGroupEditChange: (groupId, edit) => setGroupEdits({ ...groupEdits, [groupId]: edit }),
          onSaveGroup: saveGroup,
        }}
      />
      <IntentAlertDialog
        state={{
          open: pendingDeleteGroup !== null,
          onOpenChange: (open) => {
            if (!open) setPendingDeleteGroup(null);
          },
        }}
        content={{
          intent: "destructive",
          icon: Trash2,
          title: t("models.library.labels.deleteGroupConfirmTitle"),
          description: t("models.library.labels.deleteGroupConfirmDescription", {
            count: pendingDeleteGroup
              ? viewModel.labelDefinitions.filter((label) => label.group_id === pendingDeleteGroup.group_id).length
              : 0,
          }),
          cancelLabel: t("common.actions.cancel"),
        }}
        actions={{
          primary: {
            label: t("common.actions.delete"),
            variant: "destructive",
            loadingLabel: t("common.states.saving"),
            loading: isSaving,
            disabled: isSaving,
            icon: Trash2,
            onClick: confirmDeleteGroup,
          },
        }}
      />
    </>
  );
};
