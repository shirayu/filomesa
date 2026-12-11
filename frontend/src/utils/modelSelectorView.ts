import type { ModelLabelDefinition, ModelResponse, ModelSetting } from "@/types/api/types.gen";
import type { ByteSize, ModelAnnotationKey, ModelLabelId, ProviderId, WireModelId } from "@/types/semantic-types.gen";
import { getModelLabelIcon, getModelLabelName } from "@/utils/modelLabels";
import { splitOnWhitespace } from "@/utils/whitespace";
import type { ChatModelViewSettings } from "./modelMeta";
import {
  MODEL_SIZE_RANGE_MAX_BYTES,
  type ModelCapabilityFilter,
  type ModelSelectorFacets,
  type ModelSelectorFilterSortState,
  type ModelSizeRange,
  type ModelSortMode,
} from "./modelSelectorStorage";

export type {
  ModelRunningFilter,
  ModelSelectorFacetOption,
  ModelSelectorFacets,
  ModelSelectorFilterSortState,
  ModelSelectorLabelFacetOption,
  ModelSortMode,
} from "./modelSelectorStorage";
export { DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE } from "./modelSelectorStorage";

interface ApplyModelSelectorViewOptions {
  models: ModelResponse[];
  filterText: string;
  settings: ChatModelViewSettings;
  state: ModelSelectorFilterSortState;
  runningModels: Set<WireModelId>;
  getModelPreference: (modelAnnotationKey: ModelAnnotationKey) => ModelSetting | null | undefined;
  labelDefinitions?: ModelLabelDefinition[];
  pinFavoritesFirst?: boolean;
}

interface ModelSelectorContext {
  model: ModelResponse;
  preference: ModelSetting | null | undefined;
  provider: ProviderId | null;
  providerLabel: string;
  family: string;
  sizeBytes: ByteSize | null;
  contextWindowTokens: number | null;
  isRunning: boolean;
  labelIds: ModelLabelId[];
  searchText: string;
  originalIndex: number;
}

function providerKey(model: ModelResponse): ProviderId | null {
  if (model.provider_id) {
    return model.provider_id;
  }
  return null;
}

function providerLabel(model: ModelResponse): string {
  return (
    model.provider_name ??
    model.provider ??
    providerKey(model) ??
    (model.id.includes("/") ? model.id.split("/")[0] : "")
  );
}

function familyKey(model: ModelResponse): string {
  return model.model_family ?? model.id;
}

function matchesSizeFilter(
  sizeBytes: ByteSize | null,
  sizeRange: ModelSizeRange,
  includeUnknownSize: boolean,
): boolean {
  if (sizeBytes === null) return includeUnknownSize;
  if (sizeBytes < sizeRange.minBytes) return false;
  if (sizeRange.maxBytes >= MODEL_SIZE_RANGE_MAX_BYTES) return true;
  return sizeBytes <= sizeRange.maxBytes;
}

function labelNameMap(labelDefinitions: ModelLabelDefinition[]): Map<ModelLabelId, string> {
  return new Map(
    labelDefinitions.map((definition) => [
      definition.label_id,
      getModelLabelName(definition) || getModelLabelIcon(definition) || definition.label_id,
    ]),
  );
}

function modelSearchText(
  model: ModelResponse,
  preference: ModelSetting | null | undefined,
  labelNames: Map<ModelLabelId, string>,
): string {
  const labelText = (preference?.label_ids ?? []).map((labelId) => labelNames.get(labelId) ?? labelId).join(" ");
  return [
    model.id,
    model.name ?? "",
    preference?.alias ?? "",
    preference?.notes ?? "",
    providerLabel(model),
    familyKey(model),
    labelText,
  ]
    .join(" ")
    .toLowerCase();
}

function matchesText(searchText: string, filterText: string): boolean {
  const tokens = splitOnWhitespace(filterText.trim().toLowerCase());
  return tokens.every((token) => searchText.includes(token));
}

function matchesDirectionalCapability(
  model: ModelResponse,
  capability: Exclude<ModelCapabilityFilter, "reasoning_enabled">,
): boolean {
  return capability === "all" || model.capabilities?.[capability] === "supported";
}

function matchesReasoningEnabled(model: ModelResponse): boolean {
  return model.capabilities?.reasoning === "supported";
}

function matchesCapabilityFilter(model: ModelResponse, capability: ModelCapabilityFilter): boolean {
  return capability === "reasoning_enabled"
    ? matchesReasoningEnabled(model)
    : matchesDirectionalCapability(model, capability);
}

function compareStrings(left: string, right: string): number {
  return left.localeCompare(right, undefined, { sensitivity: "base", numeric: true });
}

function displayName(model: ModelResponse, preference: ModelSetting | null | undefined): string {
  return preference?.alias || model.name || model.id;
}

export function buildModelSelectorFacets(
  models: ModelResponse[],
  getModelPreference: (modelAnnotationKey: ModelAnnotationKey) => ModelSetting | null | undefined,
  labelDefinitions: ModelLabelDefinition[] = [],
): ModelSelectorFacets {
  const providers = new Map<ProviderId, string>();
  const labels = new Map<ModelLabelId, { label: string; labelDefinition?: ModelLabelDefinition }>(
    labelDefinitions.map((definition) => [
      definition.label_id,
      {
        label: getModelLabelName(definition) || getModelLabelIcon(definition) || definition.label_id,
        labelDefinition: definition,
      },
    ]),
  );

  for (const model of models) {
    const provider = providerKey(model);
    if (provider) providers.set(provider, providerLabel(model) || provider);
    for (const labelId of getModelPreference(model.canonical_model_key)?.label_ids ?? []) {
      labels.set(labelId, labels.get(labelId) ?? { label: labelId });
    }
  }

  const toOptions = <T extends string>(source: Map<T, string>) =>
    Array.from(source.entries())
      .sort((left, right) => compareStrings(left[1], right[1]))
      .map(([value, label]) => ({ value, label }));

  return {
    providers: toOptions(providers),
    labels: Array.from(labels.entries())
      .sort((left, right) => compareStrings(left[1].label, right[1].label))
      .map(([value, option]) => ({ value, ...option })),
  };
}

function buildContext(
  model: ModelResponse,
  originalIndex: number,
  options: ApplyModelSelectorViewOptions,
  labelNames: Map<ModelLabelId, string>,
): ModelSelectorContext {
  const preference = options.getModelPreference(model.canonical_model_key);
  return {
    model,
    preference,
    provider: providerKey(model),
    providerLabel: providerLabel(model),
    family: familyKey(model),
    sizeBytes: model.estimated_vram_bytes ?? null,
    contextWindowTokens: model.context_window_tokens ?? null,
    isRunning: options.runningModels.has(model.id),
    labelIds: preference?.label_ids ?? [],
    searchText: modelSearchText(model, preference, labelNames),
    originalIndex,
  };
}

function matchesLabelFilter(context: ModelSelectorContext, state: ModelSelectorFilterSortState): boolean {
  if (state.labelFilterMode === "all") return true;
  if (state.labelFilterMode === "any") return context.labelIds.length > 0;
  if (state.labelFilterMode === "none") return context.labelIds.length === 0;
  return state.labelId !== null && context.labelIds.some((labelId) => labelId === state.labelId);
}

function matchesModelSelectorFilters(
  context: ModelSelectorContext,
  state: ModelSelectorFilterSortState,
  filterText: string,
): boolean {
  const checks = [
    matchesCapabilityFilter(context.model, state.capabilityFilter),
    state.runningFilter !== "running" || (context.model.supports_model_management === true && context.isRunning),
    state.runningFilter !== "stopped" || !context.isRunning,
    state.providerId === null || context.provider === state.providerId,
    matchesSizeFilter(context.sizeBytes, state.sizeRange, state.includeUnknownSize),
    state.favoriteFilter !== "favorite" || context.preference?.favorite === true,
    matchesLabelFilter(context, state),
    matchesText(context.searchText, filterText),
  ];
  return checks.every(Boolean);
}

type ContextComparator = (left: ModelSelectorContext, right: ModelSelectorContext) => number;

function byDisplayName(left: ModelSelectorContext, right: ModelSelectorContext): number {
  return compareStrings(displayName(left.model, left.preference), displayName(right.model, right.preference));
}

function buildSortComparator(
  state: ModelSelectorFilterSortState,
  runningModels: Set<WireModelId>,
  pinFavoritesFirst: boolean,
): ContextComparator {
  const favoriteComparator: ContextComparator = (left, right) =>
    Number(right.preference?.favorite === true) - Number(left.preference?.favorite === true);
  const sortComparators: Record<ModelSortMode, ContextComparator> = {
    default: () => 0,
    name: byDisplayName,
    provider: (left, right) => compareStrings(left.providerLabel, right.providerLabel) || byDisplayName(left, right),
    size_asc: (left, right) =>
      (left.sizeBytes ?? Number.POSITIVE_INFINITY) - (right.sizeBytes ?? Number.POSITIVE_INFINITY),
    size_desc: (left, right) => (right.sizeBytes ?? -1) - (left.sizeBytes ?? -1),
    context_window_asc: (left, right) =>
      (left.contextWindowTokens ?? Number.POSITIVE_INFINITY) - (right.contextWindowTokens ?? Number.POSITIVE_INFINITY),
    context_window_desc: (left, right) => (right.contextWindowTokens ?? -1) - (left.contextWindowTokens ?? -1),
    running: (left, right) => Number(runningModels.has(right.model.id)) - Number(runningModels.has(left.model.id)),
    favorite: favoriteComparator,
  };

  return (left, right) => {
    const pinnedResult = pinFavoritesFirst ? favoriteComparator(left, right) : 0;
    const sortResult = sortComparators[state.sortMode](left, right);
    return pinnedResult || sortResult || left.originalIndex - right.originalIndex;
  };
}

export function applyModelSelectorView({
  models,
  filterText,
  settings,
  state,
  runningModels,
  getModelPreference,
  labelDefinitions = [],
  pinFavoritesFirst = false,
}: ApplyModelSelectorViewOptions): ModelResponse[] {
  const labelNames = labelNameMap(labelDefinitions);
  return models
    .map((model, index) =>
      buildContext(
        model,
        index,
        { models, filterText, settings, state, runningModels, getModelPreference, labelDefinitions },
        labelNames,
      ),
    )
    .filter((context) => matchesModelSelectorFilters(context, state, filterText))
    .sort(buildSortComparator(state, runningModels, pinFavoritesFirst))
    .map((context) => context.model);
}
