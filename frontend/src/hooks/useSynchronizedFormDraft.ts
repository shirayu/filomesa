import { useCallback, useEffect, useRef } from "react";
import type { FieldValues, UseFormGetValues, UseFormReset } from "react-hook-form";

type PlainRecord = Record<string, unknown>;
const EMPTY_FIELD_GROUPS: readonly (readonly string[])[] = [];

export interface SynchronizedFormDraftResult<TValues extends FieldValues> {
  discard: () => void;
  save: <TResult>(
    operation: () => Promise<TResult>,
    valuesFromResult: (result: TResult) => TValues,
  ) => Promise<TResult>;
}

export const synchronizeFormDraft = <TValues extends FieldValues>(
  baseline: TValues,
  draft: TValues,
  latest: TValues,
  groupedFields: readonly (readonly string[])[] = [],
  groupedFieldGroups: readonly (readonly string[])[] = [],
): TValues => {
  const groupedPaths = new Set(groupedFields.map((path) => path.join(".")));
  const groupedSets = groupedFieldGroups.map((group) => group.map((path) => path.split(".")));
  return Object.assign({}, baseline, syncFormValue(baseline, draft, latest, "", groupedPaths, groupedSets));
};

const syncFormValue = (
  previous: unknown,
  current: unknown,
  incoming: unknown,
  path: string,
  groupedPaths: ReadonlySet<string>,
  groupedSets: readonly (readonly string[][])[],
): unknown => {
  if (groupedPaths.has(path) || !isPlainRecord(previous) || !isPlainRecord(current) || !isPlainRecord(incoming)) {
    return areFormValuesEqual(current, previous) ? incoming : current;
  }
  return syncFormRecord(previous, current, incoming, path, groupedPaths, groupedSets);
};

const syncFormRecord = (
  previous: PlainRecord,
  current: PlainRecord,
  incoming: PlainRecord,
  path: string,
  groupedPaths: ReadonlySet<string>,
  groupedSets: readonly (readonly string[][])[],
): PlainRecord => {
  const keys = new Set([...Object.keys(previous), ...Object.keys(current), ...Object.keys(incoming)]);
  const { next, consumed } = syncGroupedFields(previous, current, incoming, path, groupedSets);
  for (const key of keys) {
    if (consumed.has(key) || !Object.hasOwn(incoming, key)) continue;
    const childPath = path ? `${path}.${key}` : key;
    next[key] = syncFormValue(previous[key], current[key], incoming[key], childPath, groupedPaths, groupedSets);
  }
  return next;
};

const syncGroupedFields = (
  previous: PlainRecord,
  current: PlainRecord,
  incoming: PlainRecord,
  path: string,
  groupedSets: readonly (readonly string[][])[],
): { next: PlainRecord; consumed: Set<string> } => {
  const next: PlainRecord = {};
  const consumed = new Set<string>();
  for (const group of groupedSets) {
    if (!groupBelongsToPath(group, path) || group.some((fieldPath) => fieldPath.length === 0)) continue;
    const names = group.map((fieldPath) => fieldPath[fieldPath.length - 1]);
    if (names.some((name) => !Object.hasOwn(incoming, name))) continue;
    const isClean = names.every((name) => areFormValuesEqual(current[name], previous[name]));
    for (const name of names) {
      next[name] = isClean ? incoming[name] : current[name];
      consumed.add(name);
    }
  }
  return { next, consumed };
};

const groupBelongsToPath = (group: readonly string[][], path: string): boolean =>
  group.every((fieldPath) => fieldPath.slice(0, -1).join(".") === path);

const areFormValuesEqual = (left: unknown, right: unknown): boolean => {
  if (Object.is(left, right)) return true;
  if (Array.isArray(left) || Array.isArray(right)) {
    return (
      Array.isArray(left) &&
      Array.isArray(right) &&
      left.length === right.length &&
      left.every((value, index) => areFormValuesEqual(value, right[index]))
    );
  }
  if (!isPlainRecord(left) || !isPlainRecord(right)) return false;
  const leftKeys = Object.keys(left);
  const rightKeys = Object.keys(right);
  return (
    leftKeys.length === rightKeys.length &&
    leftKeys.every((key) => Object.hasOwn(right, key) && areFormValuesEqual(left[key], right[key]))
  );
};

export function useSynchronizedFormDraft<TValues extends FieldValues>({
  values,
  getValues,
  reset,
  groupedFields = EMPTY_FIELD_GROUPS,
  groupedFieldGroups = EMPTY_FIELD_GROUPS,
}: {
  values: TValues;
  getValues: UseFormGetValues<TValues>;
  reset: UseFormReset<TValues>;
  groupedFields?: readonly (readonly string[])[];
  groupedFieldGroups?: readonly (readonly string[])[];
}): SynchronizedFormDraftResult<TValues> {
  const baselineRef = useRef(values);
  const latestRef = useRef(values);
  const pendingLatestRef = useRef<TValues | null>(null);
  const staleSourceRef = useRef<TValues | null>(null);
  const savingRef = useRef(false);

  const applyLatest = useCallback(
    (baseline: TValues, draft: TValues, latest: TValues, forceRebase = false) => {
      const baselineChanged = !areFormValuesEqual(baselineRef.current, latest);
      if (!forceRebase && areFormValuesEqual(baseline, latest)) return;
      if (!baselineChanged && areFormValuesEqual(draft, latest)) return;
      const nextDraft = synchronizeFormDraft(baseline, draft, latest, groupedFields, groupedFieldGroups);
      baselineRef.current = latest;
      reset(latest);
      if (!areFormValuesEqual(nextDraft, latest)) {
        reset(nextDraft, { keepDefaultValues: true });
      }
    },
    [groupedFieldGroups, groupedFields, reset],
  );

  useEffect(() => {
    if (savingRef.current) {
      latestRef.current = values;
      pendingLatestRef.current = values;
      return;
    }
    if (staleSourceRef.current && areFormValuesEqual(staleSourceRef.current, values)) {
      staleSourceRef.current = null;
      return;
    }
    latestRef.current = values;
    applyLatest(baselineRef.current, getValues(), values);
  }, [applyLatest, getValues, values]);

  const discard = useCallback(() => {
    const latest = latestRef.current;
    savingRef.current = false;
    pendingLatestRef.current = null;
    baselineRef.current = latest;
    reset(latest);
  }, [reset]);

  const save = useCallback(
    async <TResult>(operation: () => Promise<TResult>, valuesFromResult: (result: TResult) => TValues) => {
      const submitted = getValues();
      savingRef.current = true;
      pendingLatestRef.current = null;
      try {
        const result = await operation();
        const latest = valuesFromResult(result);
        staleSourceRef.current = pendingLatestRef.current ?? latestRef.current;
        latestRef.current = latest;
        applyLatest(submitted, getValues(), latest, true);
        return result;
      } catch (error) {
        const latest = pendingLatestRef.current ?? latestRef.current;
        latestRef.current = latest;
        applyLatest(baselineRef.current, getValues(), latest);
        throw error;
      } finally {
        savingRef.current = false;
        pendingLatestRef.current = null;
      }
    },
    [applyLatest, getValues],
  );

  return { discard, save };
}

const isPlainRecord = (value: unknown): value is PlainRecord =>
  value !== null && typeof value === "object" && !Array.isArray(value);
