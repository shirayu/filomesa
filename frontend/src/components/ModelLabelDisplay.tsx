import type { CSSProperties } from "react";
import { Badge } from "@/components/ui/badge";
import type { ModelLabelDefinition, ModelLabelGroupDefinition } from "@/types/api/types.gen";
import {
  getModelLabelAccessibleName,
  getModelLabelFallbackText,
  getModelLabelIcon,
  getModelLabelName,
} from "@/utils/modelLabels";

export const modelLabelGroupAccentStyle = (group?: ModelLabelGroupDefinition): CSSProperties | undefined =>
  group?.color ? { borderColor: group.color, color: group.color } : undefined;

export const modelLabelGroupRowStyle = (group?: ModelLabelGroupDefinition): CSSProperties | undefined =>
  group?.color ? { boxShadow: `inset 3px 0 0 0 ${group.color}` } : undefined;

export const ModelLabelInlineContent = ({ label }: { label: ModelLabelDefinition }) => {
  const name = getModelLabelName(label);
  const icon = getModelLabelIcon(label);
  return (
    <>
      {icon ? <span aria-hidden={name !== ""}>{icon}</span> : null}
      {name ? <span>{name}</span> : <span className="sr-only">{getModelLabelFallbackText(label)}</span>}
    </>
  );
};

export const ModelLabelBadge = ({
  label,
  group,
}: {
  label: ModelLabelDefinition;
  group?: ModelLabelGroupDefinition;
}) => (
  <Badge
    variant="outline"
    className="gap-1 border-l-4 border-l-border"
    style={modelLabelGroupAccentStyle(group)}
    title={getModelLabelAccessibleName(label)}
  >
    <ModelLabelInlineContent label={label} />
  </Badge>
);

export const ModelLabelChip = ({ label }: { label: ModelLabelDefinition }) => (
  <span
    className="inline-flex items-center gap-1 rounded border border-border bg-muted px-1.5 py-0.5 text-xs text-muted-foreground"
    title={getModelLabelAccessibleName(label)}
  >
    <ModelLabelInlineContent label={label} />
  </span>
);
