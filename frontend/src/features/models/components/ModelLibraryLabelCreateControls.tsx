import { Plus } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import type { ModelLabelGroupDefinition } from "@/types/api/types.gen";
import { type ModelLabelGroupId, parseModelLabelGroupId } from "@/types/semantic-types.gen";
import { ModelLibraryIconInput } from "./ModelLibraryIconInput";
import { GROUP_SENTINELS } from "./modelLibrarySentinels";

const parseOptionalGroupId = (value: string): ModelLabelGroupId | null =>
  value === GROUP_SENTINELS.unassignedGroup ? null : parseModelLabelGroupId(value);

export type LabelCreateDraft = {
  newLabelName: string;
  newLabelIcon: string;
  newLabelGroupId: ModelLabelGroupId | null;
  duplicateNewLabel: boolean;
  onNewLabelNameChange: (value: string) => void;
  onNewLabelIconChange: (value: string) => void;
  onNewLabelGroupChange: (value: ModelLabelGroupId | null) => void;
};

type LabelCreateControlsProps = {
  groups: ModelLabelGroupDefinition[];
  isSaving: boolean;
  onCreateLabel: () => void;
  draft: LabelCreateDraft;
};

export const LabelCreateControls = ({ groups, isSaving, onCreateLabel, draft }: LabelCreateControlsProps) => {
  const {
    newLabelName,
    newLabelIcon,
    newLabelGroupId,
    duplicateNewLabel,
    onNewLabelNameChange,
    onNewLabelIconChange,
    onNewLabelGroupChange,
  } = draft;
  const { t } = useTranslation();
  // lint: closed-contract-boundary-exempt - Radix Select value prop is a third-party string-typed API
  const groupSelectValue: string = newLabelGroupId ?? GROUP_SENTINELS.unassignedGroup;
  return (
    <>
      <ModelLibraryIconInput
        label={t("models.library.labels.icon")}
        value={newLabelIcon}
        onChange={onNewLabelIconChange}
        inputAriaLabel={t("models.library.labels.newIcon")}
        placeholder={t("models.library.labels.icon")}
        maxLength={32}
      />
      <div className="space-y-2">
        <Label htmlFor="model-library-new-label-name">{t("models.library.labels.name")}</Label>
        <Input
          id="model-library-new-label-name"
          value={newLabelName}
          onChange={(event) => onNewLabelNameChange(event.target.value)}
          placeholder={t("models.library.labels.newPlaceholder")}
        />
        {duplicateNewLabel ? (
          <p className="text-sm text-destructive">{t("models.library.labels.duplicateName")}</p>
        ) : null}
      </div>
      <div className="flex flex-col items-start gap-2">
        <Label>{t("models.library.labels.group")}</Label>
        <Select value={groupSelectValue} onValueChange={(value) => onNewLabelGroupChange(parseOptionalGroupId(value))}>
          <SelectTrigger>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={GROUP_SENTINELS.unassignedGroup}>
              {t("models.library.labels.unassignedGroup")}
            </SelectItem>
            {groups.map((group) => {
              // lint: closed-contract-boundary-exempt - Radix SelectItem value prop is a third-party string-typed API
              const optionValue: string = group.group_id;
              return (
                <SelectItem key={group.group_id} value={optionValue}>
                  {group.name}
                </SelectItem>
              );
            })}
          </SelectContent>
        </Select>
      </div>
      <div className="flex items-end">
        <Button
          type="button"
          className="w-full"
          onClick={onCreateLabel}
          disabled={(!newLabelName.trim() && !newLabelIcon.trim()) || duplicateNewLabel || isSaving}
        >
          <Plus className="mr-2 h-4 w-4" />
          {t("models.library.labels.create")}
        </Button>
      </div>
    </>
  );
};
