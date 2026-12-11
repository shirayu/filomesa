import { v4 as uuidv4 } from "uuid";
import type { ModelLabelDefinitionUpdate, ModelLabelGroupDefinitionUpdate } from "@/types/api/types.gen";
import {
  type ModelLabelGroupId,
  type ModelLabelId,
  parseModelLabelGroupId,
  parseModelLabelId,
} from "@/types/semantic-types.gen";
import type { LabelEditState, LabelGroupEditState } from "./modelLibraryTypes";

const NEW_LABEL_ID_PREFIX = "ml_";
const NEW_LABEL_GROUP_ID_PREFIX = "mlg_";

export const DEFAULT_GROUP_COLORS = ["#2563eb", "#16a34a", "#d97706", "#dc2626", "#7c3aed", "#0891b2", "#be123c"];

export const createLabelId = (): ModelLabelId => {
  const suffix = uuidv4();
  return parseModelLabelId(`${NEW_LABEL_ID_PREFIX}${suffix.replaceAll("-", "")}`);
};

export const createLabelGroupId = (): ModelLabelGroupId => {
  const suffix = uuidv4();
  return parseModelLabelGroupId(`${NEW_LABEL_GROUP_ID_PREFIX}${suffix.replaceAll("-", "")}`);
};

export const editStateToUpdate = (state: LabelEditState): ModelLabelDefinitionUpdate => ({
  name: state.name.trim(),
  group_id: state.groupId,
  icon: state.icon.trim() === "" ? null : state.icon.trim(),
  description: state.description.trim() === "" ? null : state.description.trim(),
});

export const groupEditToUpdate = (state: LabelGroupEditState): ModelLabelGroupDefinitionUpdate => ({
  name: state.name.trim(),
  color: state.color,
});

export const normalizedName = (value: string) => value.trim().toLowerCase();
