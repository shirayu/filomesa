import { Plus, Trash2 } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { ModelLabelDefinition, ModelLabelGroupDefinition } from "@/types/api/types.gen";
import type { ModelLabelGroupId } from "@/types/semantic-types.gen";
import type { LabelGroupEditState, PendingLabelGroupAction } from "./modelLibraryTypes";

export type LabelGroupCreateDraft = {
  newGroupEdit: LabelGroupEditState;
  duplicateNewGroup: boolean;
  onNewGroupEditChange: (edit: LabelGroupEditState) => void;
  onCreateGroup: () => void;
};

export type LabelGroupRowEditing = {
  groupEdits: Record<string, LabelGroupEditState>;
  duplicateGroupName: (groupId: ModelLabelGroupId, name: string) => boolean;
  onGroupEditChange: (groupId: ModelLabelGroupId, edit: LabelGroupEditState) => void;
  onSaveGroup: (group: ModelLabelGroupDefinition) => void;
};

type LabelGroupsSectionProps = {
  labelsByGroup: Map<ModelLabelGroupId, ModelLabelDefinition[]>;
  groups: ModelLabelGroupDefinition[];
  isSaving: boolean;
  onPendingActionChange: (action: PendingLabelGroupAction) => void;
  createDraft: LabelGroupCreateDraft;
  rowEditing: LabelGroupRowEditing;
};

export const ModelLibraryLabelGroupsSection = ({
  labelsByGroup,
  groups,
  isSaving,
  onPendingActionChange,
  createDraft,
  rowEditing,
}: LabelGroupsSectionProps) => {
  const { newGroupEdit, duplicateNewGroup, onNewGroupEditChange, onCreateGroup } = createDraft;
  const { groupEdits, duplicateGroupName, onGroupEditChange, onSaveGroup } = rowEditing;
  const { t } = useTranslation();

  return (
    <section className="border-t border-border p-4">
      <h3 className="text-base font-semibold">{t("models.library.labels.groupsTitle")}</h3>
      <div className="mt-3 grid gap-2 md:grid-cols-[minmax(180px,1fr)_120px_auto]">
        <Input
          value={newGroupEdit.name}
          onChange={(event) => onNewGroupEditChange({ ...newGroupEdit, name: event.target.value })}
          placeholder={t("models.library.labels.groupName")}
        />
        <Input
          type="color"
          value={newGroupEdit.color}
          onChange={(event) => onNewGroupEditChange({ ...newGroupEdit, color: event.target.value })}
          aria-label={t("models.library.labels.groupColor")}
        />
        <Button
          type="button"
          onClick={onCreateGroup}
          disabled={!newGroupEdit.name.trim() || duplicateNewGroup || isSaving}
        >
          <Plus className="mr-2 h-4 w-4" />
          {t("models.library.labels.createGroup")}
        </Button>
      </div>
      {duplicateNewGroup ? (
        <p className="mt-2 text-sm text-destructive">{t("models.library.labels.duplicateGroupName")}</p>
      ) : null}
      <div className="mt-4 overflow-hidden rounded-md border border-border">
        <Table responsiveMode="scroll">
          <TableHeader>
            <TableRow>
              <TableHead>{t("models.library.labels.table.group")}</TableHead>
              <TableHead>{t("models.library.labels.table.labels")}</TableHead>
              <TableHead>{t("models.library.labels.groupColor")}</TableHead>
              <TableHead className="text-right">{t("common.labels.actions")}</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {groups.map((group) => {
              const edit = groupEdits[group.group_id] ?? { name: group.name, color: group.color ?? "#64748b" };
              const hasDuplicateGroupName = duplicateGroupName(group.group_id, edit.name);
              return (
                <TableRow key={group.group_id}>
                  <TableCell className="min-w-[220px]">
                    <div className="grid gap-2">
                      <Input
                        value={edit.name}
                        onChange={(event) => onGroupEditChange(group.group_id, { ...edit, name: event.target.value })}
                        aria-label={t("models.library.labels.groupName")}
                      />
                      {hasDuplicateGroupName ? (
                        <span className="text-sm text-destructive">
                          {t("models.library.labels.duplicateGroupName")}
                        </span>
                      ) : null}
                    </div>
                  </TableCell>
                  <TableCell className="whitespace-nowrap">
                    {t("models.library.labels.groupUsage", { count: labelsByGroup.get(group.group_id)?.length ?? 0 })}
                  </TableCell>
                  <TableCell>
                    <Input
                      type="color"
                      value={edit.color}
                      onChange={(event) => onGroupEditChange(group.group_id, { ...edit, color: event.target.value })}
                      aria-label={t("models.library.labels.groupColor")}
                      className="w-24"
                    />
                  </TableCell>
                  <TableCell className="whitespace-nowrap">
                    <div className="flex flex-wrap justify-end gap-2">
                      <Button
                        type="button"
                        size="sm"
                        onClick={() => onSaveGroup(group)}
                        disabled={!edit.name.trim() || hasDuplicateGroupName || isSaving}
                      >
                        {t("common.actions.save")}
                      </Button>
                      {/* lint: destructive-action-variant-exempt - opens the shared delete confirmation dialog, which carries the destructive affordance */}
                      <Button
                        type="button"
                        size="sm"
                        variant="ghost"
                        className="hover:text-destructive"
                        onClick={() => onPendingActionChange({ kind: "deleteGroup", group })}
                        disabled={isSaving}
                      >
                        <Trash2 className="mr-2 h-4 w-4" />
                        {t("common.actions.delete")}
                      </Button>
                    </div>
                  </TableCell>
                </TableRow>
              );
            })}
            {groups.length === 0 ? (
              <TableRow>
                <TableCell colSpan={4} className="py-8 text-center text-muted-foreground">
                  {t("models.library.labels.groupsEmpty")}
                </TableCell>
              </TableRow>
            ) : null}
          </TableBody>
        </Table>
      </div>
    </section>
  );
};
