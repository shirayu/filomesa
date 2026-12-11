import { ACCESS_METHODS, CONTAINER_RUNTIME_OPTIONS, HOST_OS_OPTIONS } from "./access-methods";

/** One radio group mirrored into one query key. An empty string means "no selection". */
export interface UrlStateKey {
  readonly query: string;
  readonly name: string;
  readonly allowed: readonly string[];
}

export type UrlSelection = Readonly<Record<string, string>>;

const values = (options: readonly { readonly value: string }[]): readonly string[] =>
  options.map((option) => option.value);

export const GET_STARTED_URL_KEYS: readonly UrlStateKey[] = [
  { query: "setup-os", name: "host-os", allowed: values(HOST_OS_OPTIONS) },
  { query: "setup-runtime", name: "container-runtime", allowed: values(CONTAINER_RUNTIME_OPTIONS) },
  { query: "setup-access", name: "access-mode", allowed: values(ACCESS_METHODS) },
];

export const NETWORK_ACCESS_URL_KEYS: readonly UrlStateKey[] = [
  { query: "access-from", name: "current-access", allowed: values(ACCESS_METHODS) },
  { query: "access-to", name: "target-access", allowed: values(ACCESS_METHODS) },
  { query: "access-runtime", name: "container-runtime", allowed: values(CONTAINER_RUNTIME_OPTIONS) },
];

export interface RestoredUrlState {
  /** Selection per radio name; invalid or missing query values fall back to `defaults`. */
  readonly selection: UrlSelection;
  /** True when at least one owned key carried a valid value. */
  readonly restored: boolean;
}

/** Reads the owned query keys from `url`. Only allowed values are adopted. */
export function readUrlState(url: URL, keys: readonly UrlStateKey[], defaults: UrlSelection): RestoredUrlState {
  const selection: Record<string, string> = {};
  let restored = false;
  for (const key of keys) {
    const value = url.searchParams.get(key.query);
    if (value !== null && key.allowed.includes(value)) {
      selection[key.name] = value;
      restored = true;
    } else {
      selection[key.name] = defaults[key.name] ?? "";
    }
  }
  return { selection, restored };
}

/** The same current/new method cannot be a change; the new method becomes unselected. */
export function normalizeNetworkAccessSelection(selection: UrlSelection): UrlSelection {
  const from = selection["current-access"];
  if (from && selection["target-access"] === from) return { ...selection, "target-access": "" };
  return selection;
}

/**
 * Returns `url` with only the owned keys rewritten: selected names are written,
 * unselected names are removed. Other query values and the hash are preserved.
 */
export function writeUrlState(url: URL, keys: readonly UrlStateKey[], selection: UrlSelection): string {
  const next = new URL(url.href);
  for (const key of keys) {
    const value = selection[key.name] ?? "";
    if (value && key.allowed.includes(value)) next.searchParams.set(key.query, value);
    else next.searchParams.delete(key.query);
  }
  return next.href;
}
