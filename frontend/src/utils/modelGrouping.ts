import type { ChatModelGroupingMode, ModelResponse } from "@/types/api/types.gen";

export interface ModelGroup {
  key: string;
  label: string;
  models: ModelResponse[];
}

function providerGroupLabel(model: ModelResponse): string {
  if (model.provider_name) return model.provider_name;
  if (model.provider) return model.provider;
  return model.id.includes("/") ? model.id.split("/")[0] : model.id;
}

function familyGroupLabel(model: ModelResponse): string {
  return model.model_family ?? model.id;
}

export function groupModels(models: ModelResponse[], groupingMode: ChatModelGroupingMode): ModelGroup[] {
  if (groupingMode === "none") {
    return [{ key: "", label: "", models }];
  }

  const groupLabelFor = groupingMode === "family" ? familyGroupLabel : providerGroupLabel;
  const groupMap = new Map<string, ModelResponse[]>();

  for (const model of models) {
    const groupLabel = groupLabelFor(model);
    const existing = groupMap.get(groupLabel);
    if (existing) {
      existing.push(model);
    } else {
      groupMap.set(groupLabel, [model]);
    }
  }

  return Array.from(groupMap.entries())
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([key, groupModels]) => ({
      key,
      label: key,
      models: groupModels,
    }));
}
