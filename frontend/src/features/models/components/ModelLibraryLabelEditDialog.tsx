import { useCallback, useState } from "react";
import { useTranslation } from "react-i18next";
import { FormModalTemplate, ModalActions, ModalFormBody, ModalFormSection } from "@/components/layout/modal-templates";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { ROUTES } from "@/constants/routes.gen";
import { useDraftDialogLifecycle } from "@/hooks/useDraftDialogLifecycle";
import type { ModelLabelDefinition, ModelLabelGroupDefinition } from "@/types/api/types.gen";
import { hasModelLabelVisibleContent } from "@/utils/modelLabels";
import { ModelLibraryIconInput } from "./ModelLibraryIconInput";
import { createLabelGroupId, DEFAULT_GROUP_COLORS } from "./modelLibraryLabelHelpers";
import { GROUP_SENTINELS } from "./modelLibrarySentinels";
import type { LabelEditState, NewGroupDraft } from "./modelLibraryTypes";

type LabelEditDialogProps = {
  label: ModelLabelDefinition | null;
  groups: ModelLabelGroupDefinition[];
  isSaving: boolean;
  duplicateName: (name: string) => boolean;
  duplicateGroupName: (name: string) => boolean;
  onOpenChange: (open: boolean) => void;
  onSave: (label: ModelLabelDefinition, edit: LabelEditState, newGroupDraft: NewGroupDraft | null) => void;
};

const labelToEditState = (label: ModelLabelDefinition): LabelEditState => ({
  name: label.name,
  icon: label.icon ?? "",
  description: label.description ?? "",
  groupId: label.group_id ?? null,
});

const canSaveLabelEdit = (
  edit: LabelEditState | null,
  hasDuplicateName: boolean,
  isCreatingNewGroup: boolean,
  newGroupName: string,
  hasDuplicateGroupName: boolean,
  isSaving: boolean,
): boolean =>
  Boolean(edit && hasModelLabelVisibleContent(edit)) &&
  !hasDuplicateName &&
  !isSaving &&
  (!isCreatingNewGroup || (newGroupName.trim() !== "" && !hasDuplicateGroupName));

type NewGroupDraftFields = {
  isCreatingNewGroup: boolean;
  newGroupName: string;
  newGroupColor: string;
  hasDuplicateGroupName: boolean;
  onNewGroupNameChange: (value: string) => void;
  onNewGroupColorChange: (value: string) => void;
};

type GroupFieldProps = {
  groups: ModelLabelGroupDefinition[];
  groupSelection: string;
  onGroupSelectionChange: (value: string) => void;
  newGroupDraft: NewGroupDraftFields;
};

const GroupField = ({ groups, groupSelection, onGroupSelectionChange, newGroupDraft }: GroupFieldProps) => {
  const {
    isCreatingNewGroup,
    newGroupName,
    newGroupColor,
    hasDuplicateGroupName,
    onNewGroupNameChange,
    onNewGroupColorChange,
  } = newGroupDraft;
  const { t } = useTranslation();
  return (
    <div className="grid gap-2">
      <Select value={groupSelection} onValueChange={onGroupSelectionChange}>
        <SelectTrigger>
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value={GROUP_SENTINELS.unassignedGroup}>{t("models.library.labels.unassignedGroup")}</SelectItem>
          {groups.map((group) => {
            // lint: closed-contract-boundary-exempt - Radix SelectItem value prop is a third-party string-typed API
            const optionValue: string = group.group_id;
            return (
              <SelectItem key={group.group_id} value={optionValue}>
                {group.name}
              </SelectItem>
            );
          })}
          <SelectItem value={GROUP_SENTINELS.newGroup}>{t("models.library.labels.newGroupOption")}</SelectItem>
        </SelectContent>
      </Select>
      {isCreatingNewGroup ? (
        <>
          <div className="flex gap-2">
            <Input
              value={newGroupName}
              onChange={(event) => onNewGroupNameChange(event.target.value)}
              placeholder={t("models.library.labels.newGroupNamePlaceholder")}
              aria-label={t("models.library.labels.newGroupNamePlaceholder")}
            />
            <Input
              type="color"
              value={newGroupColor}
              onChange={(event) => onNewGroupColorChange(event.target.value)}
              aria-label={t("models.library.labels.groupColor")}
              className="w-16 shrink-0"
            />
          </div>
          {hasDuplicateGroupName ? (
            <p className="text-sm text-destructive">{t("models.library.labels.duplicateGroupName")}</p>
          ) : null}
        </>
      ) : null}
    </div>
  );
};

export const LabelEditDialog = ({
  label,
  groups,
  isSaving,
  duplicateName,
  duplicateGroupName,
  onOpenChange,
  onSave,
}: LabelEditDialogProps) => {
  const { t } = useTranslation();
  const [edit, setEdit] = useState<LabelEditState | null>(null);
  const [groupSelection, setGroupSelection] = useState<string>(GROUP_SENTINELS.unassignedGroup);
  const [newGroupName, setNewGroupName] = useState("");
  const [newGroupColor, setNewGroupColor] = useState(DEFAULT_GROUP_COLORS[0]);

  const resetDraftFromSource = useCallback(() => {
    setEdit(label ? labelToEditState(label) : null);
    setGroupSelection(label?.group_id ?? GROUP_SENTINELS.unassignedGroup);
    setNewGroupName("");
    setNewGroupColor(DEFAULT_GROUP_COLORS[groups.length % DEFAULT_GROUP_COLORS.length]);
  }, [groups.length, label]);

  useDraftDialogLifecycle({
    open: label !== null,
    sessionKey: label?.label_id ?? null,
    resetDraftFromSource,
    resetTransientState: () => undefined,
    onOpenChange,
  });

  const open = label !== null;
  const isCreatingNewGroup = groupSelection === GROUP_SENTINELS.newGroup;
  const hasDuplicateName = edit ? edit.name.trim() !== "" && duplicateName(edit.name) : false;
  const hasDuplicateGroupName = newGroupName.trim() !== "" && duplicateGroupName(newGroupName);
  const canSave = canSaveLabelEdit(
    edit,
    hasDuplicateName,
    isCreatingNewGroup,
    newGroupName,
    hasDuplicateGroupName,
    isSaving,
  );

  const handleSave = () => {
    if (!label || !edit || !canSave) return;
    if (isCreatingNewGroup) {
      const groupId = createLabelGroupId();
      onSave(label, { ...edit, groupId }, { groupId, name: newGroupName.trim(), color: newGroupColor });
    } else {
      onSave(label, edit, null);
    }
  };

  if (!label || !edit) {
    return null;
  }

  return (
    <FormModalTemplate
      open={open}
      onOpenChange={onOpenChange}
      route={ROUTES.MODELS_LABELS}
      title={t("models.library.labels.editTitle")}
      description={t("models.library.labels.editDescription")}
      width="lg"
      footer={
        <ModalActions
          cancel={{ label: t("common.actions.cancel"), onClick: () => onOpenChange(false) }}
          primary={{
            label: isSaving ? t("common.states.saving") : t("common.actions.save"),
            onClick: handleSave,
            disabled: !canSave,
          }}
        />
      }
    >
      <ModalFormBody>
        <ModalFormSection title={t("models.library.labels.detailsSection")}>
          <ModelLibraryIconInput
            key={label.label_id}
            label={t("models.library.labels.icon")}
            value={edit.icon}
            onChange={(icon) => setEdit({ ...edit, icon })}
            inputAriaLabel={t("models.library.labels.icon")}
          />
          <div className="grid gap-2">
            <Label htmlFor="model-label-name">{t("models.library.labels.name")}</Label>
            <Input
              id="model-label-name"
              value={edit.name}
              onChange={(event) => setEdit({ ...edit, name: event.target.value })}
            />
            {hasDuplicateName ? (
              <p className="text-sm text-destructive">{t("models.library.labels.duplicateName")}</p>
            ) : null}
          </div>
          <div className="grid gap-2">
            <Label htmlFor="model-label-description">{t("models.library.labels.descriptionField")}</Label>
            <Textarea
              id="model-label-description"
              value={edit.description}
              onChange={(event) => setEdit({ ...edit, description: event.target.value })}
            />
          </div>
        </ModalFormSection>

        <ModalFormSection title={t("models.library.labels.group")}>
          <GroupField
            groups={groups}
            groupSelection={groupSelection}
            onGroupSelectionChange={setGroupSelection}
            newGroupDraft={{
              isCreatingNewGroup,
              newGroupName,
              newGroupColor,
              hasDuplicateGroupName,
              onNewGroupNameChange: setNewGroupName,
              onNewGroupColorChange: setNewGroupColor,
            }}
          />
        </ModalFormSection>
      </ModalFormBody>
    </FormModalTemplate>
  );
};
