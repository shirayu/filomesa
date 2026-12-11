import { type AccessPlanInput, type AccessPlanIssue, getHttpsUrlGuidance, hasIssue } from "./access-plan";
import { isHttpsAccessMethod } from "./access-target-contract";
import { setInputInvalid } from "./input-validation";

export interface AccessFormFields {
  publicUrlField: HTMLElement;
  publicUrlInput: HTMLInputElement;
  remoteProxyField: HTMLElement;
  remoteProxy: HTMLInputElement;
  remoteProxyAddressField: HTMLElement;
  remoteProxyAddress: HTMLInputElement;
}

// Single owner of the DOM ids shared by every page that renders AccessHttpsFields.
export function queryAccessFormFields(root: ParentNode = document): AccessFormFields | null {
  const find = <T extends HTMLElement>(selector: string) => root.querySelector<T>(selector);
  const fields = {
    publicUrlField: find("#target-public-url-field"),
    publicUrlInput: find<HTMLInputElement>("#target-public-url"),
    remoteProxyField: find("#remote-proxy-field"),
    remoteProxy: find<HTMLInputElement>("#remote-proxy"),
    remoteProxyAddressField: find("#remote-proxy-address-field"),
    remoteProxyAddress: find<HTMLInputElement>("#remote-proxy-address"),
  };
  return Object.values(fields).every(Boolean) ? (fields as AccessFormFields) : null;
}

export function clearAccessFormDetails(fields: AccessFormFields): void {
  fields.publicUrlInput.value = "";
  fields.remoteProxyAddress.value = "";
  fields.remoteProxy.checked = false;
}

export function readAccessFormInput(
  fields: AccessFormFields,
  to: string,
): Pick<AccessPlanInput, "httpsUrl" | "remoteProxyAddress" | "remoteProxy"> {
  return {
    httpsUrl: fields.publicUrlInput.value.trim(),
    remoteProxyAddress: fields.remoteProxyAddress.value.trim(),
    remoteProxy: to === "public" && fields.remoteProxy.checked,
  };
}

export function syncAccessFormFields(
  fields: AccessFormFields,
  to: string,
): { usesHttps: boolean; usesRemoteProxy: boolean } {
  const usesHttps = isHttpsAccessMethod(to);
  const usesRemoteProxy = to === "public" && fields.remoteProxy.checked;
  const guidance = getHttpsUrlGuidance(to);
  fields.publicUrlField.hidden = to !== "public";
  fields.publicUrlInput.required = to === "public";
  fields.publicUrlInput.placeholder = guidance.placeholder;
  const help = fields.publicUrlField.querySelector<HTMLElement>(`#${fields.publicUrlInput.id}-help`);
  if (help) help.textContent = guidance.help;
  fields.remoteProxyField.hidden = to !== "public";
  // Always shown alongside the switch; only editable (and required) while the switch is on.
  fields.remoteProxyAddressField.hidden = to !== "public";
  fields.remoteProxyAddress.disabled = !usesRemoteProxy;
  fields.remoteProxyAddress.required = usesRemoteProxy;
  return { usesHttps, usesRemoteProxy };
}

export function markAccessFormIssues(
  fields: AccessFormFields,
  state: { usesHttps: boolean; usesRemoteProxy: boolean },
  errors: readonly AccessPlanIssue[],
): void {
  setInputInvalid(fields.publicUrlInput, state.usesHttps && hasIssue(errors, "httpsUrl"));
  setInputInvalid(fields.remoteProxyAddress, state.usesRemoteProxy && hasIssue(errors, "remoteProxyAddress"));
}
