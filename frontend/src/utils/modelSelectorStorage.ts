import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type {
  ModelCapabilityFilter as ApiModelCapabilityFilter,
  ModelFavoriteFilter as ApiModelFavoriteFilter,
  ModelLabelFilterMode as ApiModelLabelFilterMode,
  ModelRunningFilter as ApiModelRunningFilter,
  ModelSelectorFilterSortState as ApiModelSelectorFilterSortState,
  ModelSortMode as ApiModelSortMode,
  ModelLabelDefinition,
} from "@/types/api/types.gen";
import { zModelCapabilityFilter } from "@/types/api/zod.gen";
import { type ByteSize, type ModelLabelId, type ProviderId, trustedByteSize } from "@/types/semantic-types.gen";

const GENERATED_FILTER_SORT_DEFAULTS = USER_SETTING_DEFAULTS.settings.chat.chat_model_view.filter_sort_state;
const MODEL_SELECTOR_FILTER_SORT_STATE_VERSION = GENERATED_FILTER_SORT_DEFAULTS.version;

export const CAPABILITY_FILTER_VALUES = zModelCapabilityFilter.options;
export type ModelCapabilityFilter = ApiModelCapabilityFilter;

export type ModelRunningFilter = ApiModelRunningFilter;

const BYTES_PER_GIB = 1024 ** 3;

// The size range slider operates on whole GiB steps; persisted state and filtering use bytes.
export const MODEL_SIZE_RANGE_SLIDER_MIN_GIB = GENERATED_FILTER_SORT_DEFAULTS.min_bytes / BYTES_PER_GIB;
export const MODEL_SIZE_RANGE_SLIDER_MAX_GIB = GENERATED_FILTER_SORT_DEFAULTS.max_bytes / BYTES_PER_GIB;

const MODEL_SIZE_RANGE_MIN_BYTES = GENERATED_FILTER_SORT_DEFAULTS.min_bytes;
export const MODEL_SIZE_RANGE_MAX_BYTES = GENERATED_FILTER_SORT_DEFAULTS.max_bytes;

export interface ModelSizeRange {
  minBytes: ByteSize;
  maxBytes: ByteSize;
}

export function gibToBytes(gib: number): ByteSize {
  return trustedByteSize(Math.round(gib * BYTES_PER_GIB));
}

export function bytesToGib(bytes: ByteSize): number {
  return bytes / BYTES_PER_GIB;
}

export type ModelFavoriteFilter = ApiModelFavoriteFilter;

export type ModelSortMode = ApiModelSortMode;

export type ModelLabelFilterMode = ApiModelLabelFilterMode;

export interface ModelSelectorFilterSortState {
  version: typeof MODEL_SELECTOR_FILTER_SORT_STATE_VERSION;
  capabilityFilter: ModelCapabilityFilter;
  runningFilter: ModelRunningFilter;
  sizeRange: ModelSizeRange;
  includeUnknownSize: boolean;
  favoriteFilter: ModelFavoriteFilter;
  providerId: ProviderId | null;
  labelFilterMode: ModelLabelFilterMode;
  labelId: ModelLabelId | null;
  sortMode: ModelSortMode;
}

export interface ModelSelectorFacetOption {
  value: string;
  label: string;
}

export interface ModelSelectorLabelFacetOption extends ModelSelectorFacetOption {
  labelDefinition?: ModelLabelDefinition;
}

export interface ModelSelectorFacets {
  providers: ModelSelectorFacetOption[];
  labels: ModelSelectorLabelFacetOption[];
}

const DEFAULT_MODEL_SIZE_RANGE: ModelSizeRange = {
  minBytes: MODEL_SIZE_RANGE_MIN_BYTES,
  maxBytes: MODEL_SIZE_RANGE_MAX_BYTES,
};

export const noProviderId = (): ProviderId | null => null;

const generatedDefaultProviderId = (): ProviderId | null => {
  const generatedDefaultProvider = GENERATED_FILTER_SORT_DEFAULTS.provider_id;
  return generatedDefaultProvider === null ? noProviderId() : generatedDefaultProvider;
};

export const DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE: ModelSelectorFilterSortState = {
  version: MODEL_SELECTOR_FILTER_SORT_STATE_VERSION,
  capabilityFilter: GENERATED_FILTER_SORT_DEFAULTS.capability_filter,
  runningFilter: GENERATED_FILTER_SORT_DEFAULTS.running_filter,
  sizeRange: DEFAULT_MODEL_SIZE_RANGE,
  includeUnknownSize: GENERATED_FILTER_SORT_DEFAULTS.include_unknown_size,
  favoriteFilter: GENERATED_FILTER_SORT_DEFAULTS.favorite_filter,
  providerId: generatedDefaultProviderId(),
  labelFilterMode: GENERATED_FILTER_SORT_DEFAULTS.label_filter_mode,
  labelId: GENERATED_FILTER_SORT_DEFAULTS.label_id,
  sortMode: GENERATED_FILTER_SORT_DEFAULTS.sort_mode,
};

export function fromApiFilterSortState(
  api: ApiModelSelectorFilterSortState | null | undefined,
): ModelSelectorFilterSortState {
  return {
    version: MODEL_SELECTOR_FILTER_SORT_STATE_VERSION,
    capabilityFilter: api?.capability_filter ?? DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE.capabilityFilter,
    runningFilter: api?.running_filter ?? DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE.runningFilter,
    sizeRange: {
      minBytes: api?.min_bytes ?? DEFAULT_MODEL_SIZE_RANGE.minBytes,
      maxBytes: api?.max_bytes ?? DEFAULT_MODEL_SIZE_RANGE.maxBytes,
    },
    includeUnknownSize: api?.include_unknown_size ?? DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE.includeUnknownSize,
    favoriteFilter: api?.favorite_filter ?? DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE.favoriteFilter,
    providerId: api?.provider_id ?? DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE.providerId,
    labelFilterMode: api?.label_filter_mode ?? DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE.labelFilterMode,
    labelId: api?.label_id ?? DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE.labelId,
    sortMode: api?.sort_mode ?? DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE.sortMode,
  };
}

export function toApiFilterSortState(state: ModelSelectorFilterSortState): Required<ApiModelSelectorFilterSortState> {
  return {
    version: state.version,
    capability_filter: state.capabilityFilter,
    running_filter: state.runningFilter,
    min_bytes: state.sizeRange.minBytes,
    max_bytes: state.sizeRange.maxBytes,
    include_unknown_size: state.includeUnknownSize,
    favorite_filter: state.favoriteFilter,
    provider_id: state.providerId,
    label_filter_mode: state.labelFilterMode,
    label_id: state.labelId,
    sort_mode: state.sortMode,
  };
}
