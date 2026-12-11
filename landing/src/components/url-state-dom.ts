import { type UrlSelection, type UrlStateKey, writeUrlState } from "./url-state";

export function checkedRadioValue(name: string): string {
  return document.querySelector<HTMLInputElement>(`input[name="${name}"]:checked`)?.value ?? "";
}

/** Checks the radio with `value` in group `name`; an empty value leaves the group unselected. */
export function applyRadioSelection(selection: UrlSelection): void {
  for (const [name, value] of Object.entries(selection)) {
    for (const input of document.querySelectorAll<HTMLInputElement>(`input[name="${name}"]`)) {
      input.checked = value !== "" && input.value === value;
    }
  }
}

/** Mirrors the current radio selection into the owned query keys without adding history entries. */
export function replaceUrlSelection(keys: readonly UrlStateKey[], selection: UrlSelection): void {
  history.replaceState(history.state, "", writeUrlState(new URL(location.href), keys, selection));
}

/** Calls `onChange` for `change` events that come from radios of the given groups. */
export function onRadioChange(root: HTMLElement, names: readonly string[], onChange: () => void): void {
  root.addEventListener("change", (event) => {
    const target = event.target;
    if (target instanceof HTMLInputElement && target.type === "radio" && names.includes(target.name)) onChange();
  });
}
