import { INTERACTION_KIND } from "@/types/workflow/contracts.gen";
import type { OptionRow } from "./ShowInteractionOptionsEditor";

type InteractionKindValue = (typeof INTERACTION_KIND)[keyof typeof INTERACTION_KIND];

export interface ShowInteractionSerializeParams {
  interactionId: string;
  interactionKind: InteractionKindValue;
  component: string;
  label: string;
  title: string;
  description: string;
  action: string;
  options: OptionRow[];
  optionsFromVar: string;
  placeholder: string;
  clearOnAction: boolean;
}

const isEmptySerializeParams = ({
  interactionId,
  label,
  title,
  description,
  action,
  options,
  optionsFromVar,
  placeholder,
  clearOnAction,
}: ShowInteractionSerializeParams): boolean =>
  !interactionId &&
  !label &&
  !title &&
  !description &&
  !action &&
  options.length === 0 &&
  !optionsFromVar &&
  !placeholder &&
  clearOnAction;

const applySelectionParams = (next: Record<string, unknown>, options: OptionRow[], optionsFromVar: string): void => {
  if (optionsFromVar) {
    next.options_from = { var: optionsFromVar };
    return;
  }
  if (options.length > 0) {
    next.options = options.map(({ label, value }) => ({ label, value }));
  }
};

export const serializeShowInteractionParams = (params: ShowInteractionSerializeParams): string => {
  if (isEmptySerializeParams(params)) {
    return "";
  }
  const next: Record<string, unknown> = {
    interaction_id: params.interactionId,
    interaction_kind: params.interactionKind,
    component: params.component,
    label: params.label,
  };
  if (params.title) next.title = params.title;
  if (params.description) next.description = params.description;
  if (params.interactionKind === INTERACTION_KIND.SELECTION) {
    applySelectionParams(next, params.options, params.optionsFromVar);
  } else if (params.interactionKind === INTERACTION_KIND.INPUT) {
    if (params.placeholder) next.placeholder = params.placeholder;
  } else if (params.action) {
    next.payload = { action: params.action };
  }
  if (!params.clearOnAction) next.clear_on_action = false;
  return JSON.stringify(next, null, 2);
};
