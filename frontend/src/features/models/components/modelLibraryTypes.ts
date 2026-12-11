import type { ModelLabelDefinition, ModelLabelGroupDefinition } from "@/types/api/types.gen";
import type { ModelLabelGroupId, ModelLabelId } from "@/types/semantic-types.gen";

export type LabelEditState = {
  name: string;
  icon: string;
  description: string;
  groupId: ModelLabelGroupId | null;
};

export type LabelGroupEditState = {
  name: string;
  color: string;
};

export type NewGroupDraft = {
  groupId: ModelLabelGroupId;
  name: string;
  color: string;
};

export type PendingLabelAction =
  | { kind: "delete"; label: ModelLabelDefinition }
  | { kind: "merge"; source: ModelLabelId; target: ModelLabelId };

export type PendingLabelGroupAction = { kind: "deleteGroup"; group: ModelLabelGroupDefinition };
