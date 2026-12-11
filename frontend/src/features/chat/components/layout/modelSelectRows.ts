import type { ModelResponse } from "@/types/api/types.gen";
import type { WireModelId } from "@/types/semantic-types.gen";
import type { ModelGroup } from "@/utils/modelGrouping";

export type ModelSelectRow =
  | {
      kind: "group-header";
      key: string;
      groupKey: string;
      label: string;
      count: number;
      isCollapsed: boolean;
    }
  | {
      kind: "model";
      key: string;
      groupKey: string;
      model: ModelResponse;
      isPinned: boolean;
    }
  | {
      kind: "empty";
      key: "empty";
    };

export interface FlattenModelSelectRowsOptions {
  groups: readonly ModelGroup[];
  showGroupHeaders: boolean;
  collapsedGroups: ReadonlySet<string>;
  pinMarkedModelsFirst: boolean;
  hasVisibleMatches: boolean;
  isFavorite: (model: ModelResponse) => boolean;
}

const groupHeaderKey = (groupKey: string): string => `group-header:${groupKey}`;
const modelRowKey = (modelId: WireModelId): string => `model:${modelId}`;

export const flattenModelSelectRows = ({
  groups,
  showGroupHeaders,
  collapsedGroups,
  pinMarkedModelsFirst,
  hasVisibleMatches,
  isFavorite,
}: FlattenModelSelectRowsOptions): ModelSelectRow[] => {
  const rows: ModelSelectRow[] = [];

  for (const group of groups) {
    const isCollapsed = showGroupHeaders && collapsedGroups.has(group.key);

    if (showGroupHeaders && group.label) {
      rows.push({
        kind: "group-header",
        key: groupHeaderKey(group.key),
        groupKey: group.key,
        label: group.label,
        count: group.models.length,
        isCollapsed,
      });
    }

    const models =
      isCollapsed && pinMarkedModelsFirst ? group.models.filter(isFavorite) : isCollapsed ? [] : group.models;
    for (const model of models) {
      rows.push({
        kind: "model",
        key: modelRowKey(model.id),
        groupKey: group.key,
        model,
        isPinned: isCollapsed,
      });
    }
  }

  if (!hasVisibleMatches) {
    rows.push({ kind: "empty", key: "empty" });
  }

  return rows;
};
