import { zRunningModelsStreamEvent } from "@/types/api/zod.gen";
import type { DurationMilliseconds, WireModelId } from "@/types/semantic-types.gen";

export type ModelStartupDetail = {
  /** Fraction in 0..1; null when upstream did not report valid progress. */
  progressFraction: number | null;
  /** Upstream message rendered as text; null when absent. */
  message: string | null;
};

export type LoadingModels = ReadonlyMap<WireModelId, ModelStartupDetail>;

export const EMPTY_LOADING_MODELS: LoadingModels = new Map();

/** Whole-number percentage shown for a startup fraction (rounds the float product, so 0.285 -> 28). */
export const startupProgressPercent = (fraction: number): number => Math.round(fraction * 100);

export const areSetsEqual = (left: ReadonlySet<WireModelId>, right: ReadonlySet<WireModelId>) => {
  if (left.size !== right.size) return false;
  for (const value of left) {
    if (!right.has(value)) return false;
  }
  return true;
};

export const areLoadingModelsEqual = (left: LoadingModels, right: LoadingModels) => {
  if (left.size !== right.size) return false;
  for (const [id, detail] of left) {
    const other = right.get(id);
    if (other === undefined) return false;
    if (other.progressFraction !== detail.progressFraction || other.message !== detail.message) return false;
  }
  return true;
};

const isRecord = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === "object" && !Array.isArray(value);

export type RunningModelsFrame = {
  runningModels: Set<WireModelId>;
  loadingModels: LoadingModels;
  /** Local models whose upstream inference is paused (observed upstream state, not an app setting). */
  pausedModels: ReadonlySet<WireModelId>;
  /** Backend-observed startup elapsed ms per loading model; absent for legacy frames. Not part of the projection. */
  startupElapsedByModel: ReadonlyMap<WireModelId, DurationMilliseconds>;
  catalogRefreshRequired: boolean;
};

const MAX_STARTUP_MESSAGE_LENGTH = 500;

// Optional progress/message never invalidate a structurally valid starting entry.
const sanitizeLoadingEntry = (entry: unknown): unknown => {
  if (!isRecord(entry)) return entry;
  const { progress_fraction: progress, message } = entry;
  const validProgress = typeof progress === "number" && Number.isFinite(progress) && progress >= 0 && progress <= 1;
  return {
    model_id: entry.model_id,
    // Passed through untouched so the generated schema rejects invalid values like any other contract field.
    ...entry,
    progress_fraction: validProgress ? progress : null,
    message: typeof message === "string" && message !== "" ? message.slice(0, MAX_STARTUP_MESSAGE_LENGTH) : null,
  };
};

// Maps legacy/additive wire shapes onto the generated event shape before structural validation.
const normalizeFrameCandidate = (parsed: Record<string, unknown>): Record<string, unknown> => {
  const loading = parsed.loading_models;
  return {
    running_models: parsed.running_models === undefined ? [] : parsed.running_models,
    loading_models: loading === undefined ? [] : Array.isArray(loading) ? loading.map(sanitizeLoadingEntry) : loading,
    // Frames from backends without pause observation omit the field; that means nothing is paused.
    paused_models: parsed.paused_models === undefined ? [] : parsed.paused_models,
    // Only a literal boolean true requests a refresh; missing (legacy) or malformed means false.
    catalog_refresh_required: parsed.catalog_refresh_required === true,
  };
};

export function parseRunningModels(payload: string): RunningModelsFrame | null {
  try {
    const parsed: unknown = JSON.parse(payload);
    if (!isRecord(parsed)) {
      return null;
    }
    const result = zRunningModelsStreamEvent.safeParse(normalizeFrameCandidate(parsed));
    if (!result.success) {
      return null;
    }
    const runningModels = new Set<WireModelId>(result.data.running_models);
    const loadingModels = new Map<WireModelId, ModelStartupDetail>();
    const startupElapsedByModel = new Map<WireModelId, DurationMilliseconds>();
    for (const entry of result.data.loading_models) {
      if (loadingModels.has(entry.model_id) || runningModels.has(entry.model_id)) {
        return null;
      }
      loadingModels.set(entry.model_id, {
        progressFraction: entry.progress_fraction ?? null,
        message: entry.message ?? null,
      });
      if (entry.loading_elapsed_ms != null) startupElapsedByModel.set(entry.model_id, entry.loading_elapsed_ms);
    }
    return {
      runningModels,
      loadingModels,
      pausedModels: new Set<WireModelId>(result.data.paused_models),
      startupElapsedByModel,
      catalogRefreshRequired: result.data.catalog_refresh_required,
    };
  } catch {
    return null;
  }
}
