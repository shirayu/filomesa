import type { ModelLabelDefinition } from "@/types/api/types.gen";

export const getModelLabelName = (label: ModelLabelDefinition): string => label.name.trim();

export const getModelLabelIcon = (label: ModelLabelDefinition): string => (label.icon ?? "").trim();

export const hasModelLabelVisibleContent = (label: Pick<ModelLabelDefinition, "name" | "icon">): boolean =>
  label.name.trim() !== "" || (label.icon ?? "").trim() !== "";

export const getModelLabelFallbackText = (label: ModelLabelDefinition): string => `Label ${label.label_id}`;

export const getModelLabelAccessibleName = (label: ModelLabelDefinition): string => {
  const name = getModelLabelName(label);
  if (name) return name;
  const icon = getModelLabelIcon(label);
  if (icon) return `${icon} ${getModelLabelFallbackText(label)}`;
  return getModelLabelFallbackText(label);
};

export const compareModelLabels = (left: ModelLabelDefinition, right: ModelLabelDefinition): number => {
  const leftName = getModelLabelName(left);
  const rightName = getModelLabelName(right);
  if (leftName || rightName) {
    const result = leftName.localeCompare(rightName, undefined, { sensitivity: "base", numeric: true });
    if (result !== 0) return result;
  }
  const leftIcon = getModelLabelIcon(left);
  const rightIcon = getModelLabelIcon(right);
  if (leftIcon || rightIcon) {
    const result = leftIcon.localeCompare(rightIcon, undefined, { sensitivity: "base", numeric: true });
    if (result !== 0) return result;
  }
  return left.label_id.localeCompare(right.label_id);
};
