import { type Dispatch, type SetStateAction, useState } from "react";
import type { WireModelId } from "@/types/semantic-types.gen";
import type { groupModels } from "@/utils/modelGrouping";

type UseCollapsedModelGroupsParams = {
  modelGroups: ReturnType<typeof groupModels>;
  isGroupingActive: boolean;
  selectedModel: WireModelId | null;
  modelFilter: string;
};

const expandGroup = (collapsed: Set<string>, groupKey: string): Set<string> => {
  if (!collapsed.has(groupKey)) return collapsed;
  const next = new Set(collapsed);
  next.delete(groupKey);
  return next;
};

// Expands all groups when filter text is active so results are never hidden. It must be called after
// the group adjustment so that it wins when both change at once.
const useExpandGroupsWhileFiltering = (
  modelFilter: string,
  setCollapsedGroups: Dispatch<SetStateAction<Set<string>>>,
) => {
  const [previousFilter, setPreviousFilter] = useState("");
  if (previousFilter !== modelFilter) {
    setPreviousFilter(modelFilter);
    if (modelFilter.trim()) {
      setCollapsedGroups((previous) => (previous.size === 0 ? previous : new Set()));
    }
  }
};

/** Owns which model groups are collapsed, adjusting during render when the groups or the filter change. */
export const useCollapsedModelGroups = ({
  modelGroups,
  isGroupingActive,
  selectedModel,
  modelFilter,
}: UseCollapsedModelGroupsParams) => {
  const [collapsedGroups, setCollapsedGroups] = useState<Set<string>>(new Set());
  // Adjusted during render: the collapse state follows the group keys and the selected group.
  const [groupState, setGroupState] = useState<{ groupKeys: string; selectedGroupKey: string | null }>({
    groupKeys: "",
    selectedGroupKey: null,
  });
  if (!isGroupingActive) {
    if (collapsedGroups.size > 0) setCollapsedGroups(new Set());
  } else {
    const groupKeys = modelGroups.map((g) => g.key).join(",");
    const selectedGroupKey = modelGroups.find((g) => g.models.some((m) => m.id === selectedModel))?.key ?? null;
    if (groupState.groupKeys !== groupKeys) {
      setGroupState({ groupKeys, selectedGroupKey });
      setCollapsedGroups(new Set(modelGroups.map((g) => g.key).filter((k) => k !== selectedGroupKey)));
    } else if (groupState.selectedGroupKey !== selectedGroupKey) {
      setGroupState({ groupKeys, selectedGroupKey });
      if (groupState.selectedGroupKey === null && selectedGroupKey !== null) {
        setCollapsedGroups((previous) => expandGroup(previous, selectedGroupKey));
      }
    }
  }

  useExpandGroupsWhileFiltering(modelFilter, setCollapsedGroups);

  return [collapsedGroups, setCollapsedGroups] as const;
};
