import { useTranslation } from "react-i18next";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { SelectContent, SelectItem, SelectTrigger, SelectValue, TypedSelect } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import {
  INTERACTION_COMPONENT,
  INTERACTION_COMPONENTS,
  INTERACTION_KIND,
  INTERACTION_KINDS,
} from "@/types/workflow/contracts.gen";
import { OptionsEditor, parseOptions } from "./ShowInteractionOptionsEditor";
import {
  type ShowInteractionSerializeParams,
  serializeShowInteractionParams,
} from "./showInteractionFormSerialization";
import { asObject, safeParse } from "./stepParamsEditorUtils";

interface Props {
  paramsJson: string;
  onChange: (json: string) => void;
}

type InteractionKindValue = (typeof INTERACTION_KIND)[keyof typeof INTERACTION_KIND];
type InteractionComponentValue = (typeof INTERACTION_COMPONENT)[keyof typeof INTERACTION_COMPONENT];

const DEFAULT_INTERACTION_KIND: InteractionKindValue = INTERACTION_KIND.ACTION;
const DEFAULT_INTERACTION_COMPONENT: InteractionComponentValue = INTERACTION_COMPONENT.BUTTON;

const parseInteractionKind = (raw: unknown): InteractionKindValue => {
  if (raw === INTERACTION_KIND.DISPLAY) return INTERACTION_KIND.DISPLAY;
  if (raw === INTERACTION_KIND.CONFIRMATION) return INTERACTION_KIND.CONFIRMATION;
  if (raw === INTERACTION_KIND.SELECTION) return INTERACTION_KIND.SELECTION;
  if (raw === INTERACTION_KIND.INPUT) return INTERACTION_KIND.INPUT;
  return DEFAULT_INTERACTION_KIND;
};

const parseInteractionComponent = (raw: unknown): InteractionComponentValue => {
  if (raw === INTERACTION_COMPONENT.NOTICE) return INTERACTION_COMPONENT.NOTICE;
  if (raw === INTERACTION_COMPONENT.BUTTON_GROUP) return INTERACTION_COMPONENT.BUTTON_GROUP;
  if (raw === INTERACTION_COMPONENT.TEXT_INPUT) return INTERACTION_COMPONENT.TEXT_INPUT;
  return DEFAULT_INTERACTION_COMPONENT;
};

const kindToDefaultComponent = (kind: InteractionKindValue): InteractionComponentValue => {
  if (kind === INTERACTION_KIND.DISPLAY) return INTERACTION_COMPONENT.NOTICE;
  if (kind === INTERACTION_KIND.SELECTION) return INTERACTION_COMPONENT.BUTTON_GROUP;
  if (kind === INTERACTION_KIND.INPUT) return INTERACTION_COMPONENT.TEXT_INPUT;
  return INTERACTION_COMPONENT.BUTTON;
};

const Field = ({ label, children }: { label: string; children: React.ReactNode }) => (
  <div className="space-y-1">
    <Label className="text-xs text-muted-foreground">{label}</Label>
    {children}
  </div>
);

const SI = ({ value, label }: { value: InteractionKindValue | InteractionComponentValue; label: string }) => (
  <SelectItem value={value} className="text-xs">
    {label}
  </SelectItem>
);

export const ShowInteractionForm = ({ paramsJson, onChange }: Props) => {
  const { t } = useTranslation();
  const parsed = asObject(safeParse(paramsJson));

  const interactionId = typeof parsed.interaction_id === "string" ? parsed.interaction_id : "";
  const interactionKind = parseInteractionKind(parsed.interaction_kind);
  const component = parseInteractionComponent(parsed.component);
  const label = typeof parsed.label === "string" ? parsed.label : "";
  const title = typeof parsed.title === "string" ? parsed.title : "";
  const description = typeof parsed.description === "string" ? parsed.description : "";
  const rawAction = asObject(parsed.payload).action;
  const payloadAction = typeof rawAction === "string" ? rawAction : "";
  const options = parseOptions(parsed.options);
  const rawOptionsFromVar = asObject(parsed.options_from).var;
  const optionsFromVar = typeof rawOptionsFromVar === "string" ? rawOptionsFromVar : "";
  const placeholder = typeof parsed.placeholder === "string" ? parsed.placeholder : "";
  const clearOnAction = typeof parsed.clear_on_action === "boolean" ? parsed.clear_on_action : true;

  const serializeCurrent = (overrides: Partial<ShowInteractionSerializeParams>) =>
    serializeShowInteractionParams({
      interactionId,
      interactionKind,
      component,
      label,
      title,
      description,
      action: payloadAction,
      options,
      optionsFromVar,
      placeholder,
      clearOnAction,
      ...overrides,
    });

  const isSelection = interactionKind === INTERACTION_KIND.SELECTION;
  const isInput = interactionKind === INTERACTION_KIND.INPUT;

  return (
    <div className="space-y-2">
      <Field label={t("chat.parameters.workflows.dialog.showInteractionId")}>
        <Input
          className="h-7 text-xs"
          placeholder={t("chat.parameters.workflows.dialog.showInteractionIdPlaceholder")}
          value={interactionId}
          onChange={(e) =>
            onChange(
              serializeCurrent({
                interactionId: e.target.value,
              }),
            )
          }
        />
      </Field>

      <Field label={t("chat.parameters.workflows.dialog.showInteractionKind")}>
        <TypedSelect
          allowedValues={INTERACTION_KINDS}
          value={interactionKind}
          onValueChange={(nextKind) => {
            onChange(serializeCurrent({ interactionKind: nextKind, component: kindToDefaultComponent(nextKind) }));
          }}
        >
          <SelectTrigger className="h-7 text-xs">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SI
              value={INTERACTION_KIND.ACTION}
              label={t("chat.parameters.workflows.dialog.showInteractionKindAction")}
            />
            <SI
              value={INTERACTION_KIND.DISPLAY}
              label={t("chat.parameters.workflows.dialog.showInteractionKindDisplay")}
            />
            <SI
              value={INTERACTION_KIND.CONFIRMATION}
              label={t("chat.parameters.workflows.dialog.showInteractionKindConfirmation")}
            />
            <SI
              value={INTERACTION_KIND.SELECTION}
              label={t("chat.parameters.workflows.dialog.showInteractionKindSelection")}
            />
            <SI value={INTERACTION_KIND.INPUT} label={t("chat.parameters.workflows.dialog.showInteractionKindInput")} />
          </SelectContent>
        </TypedSelect>
      </Field>

      <Field label={t("chat.parameters.workflows.dialog.showInteractionComponent")}>
        <TypedSelect
          allowedValues={INTERACTION_COMPONENTS}
          value={component}
          onValueChange={(nextComponent) => onChange(serializeCurrent({ component: nextComponent }))}
        >
          <SelectTrigger className="h-7 text-xs">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SI
              value={INTERACTION_COMPONENT.BUTTON}
              label={t("chat.parameters.workflows.dialog.showInteractionComponentButton")}
            />
            <SI
              value={INTERACTION_COMPONENT.BUTTON_GROUP}
              label={t("chat.parameters.workflows.dialog.showInteractionComponentButtonGroup")}
            />
            <SI
              value={INTERACTION_COMPONENT.NOTICE}
              label={t("chat.parameters.workflows.dialog.showInteractionComponentNotice")}
            />
            <SI
              value={INTERACTION_COMPONENT.TEXT_INPUT}
              label={t("chat.parameters.workflows.dialog.showInteractionComponentTextInput")}
            />
          </SelectContent>
        </TypedSelect>
      </Field>

      <Field label={t("chat.parameters.workflows.dialog.showInteractionLabel")}>
        <Input
          className="h-7 text-xs"
          placeholder={t("chat.parameters.workflows.dialog.showInteractionLabelPlaceholder")}
          value={label}
          onChange={(e) => onChange(serializeCurrent({ label: e.target.value }))}
        />
      </Field>

      <Field label={t("chat.parameters.workflows.dialog.showInteractionTitle")}>
        <Input
          className="h-7 text-xs"
          placeholder={t("chat.parameters.workflows.dialog.showInteractionTitlePlaceholder")}
          value={title}
          onChange={(e) => onChange(serializeCurrent({ title: e.target.value }))}
        />
      </Field>

      <Field label={t("chat.parameters.workflows.dialog.showInteractionDescription")}>
        <Textarea
          className="min-h-[72px] text-xs"
          placeholder={t("chat.parameters.workflows.dialog.showInteractionDescriptionPlaceholder")}
          value={description}
          onChange={(e) => onChange(serializeCurrent({ description: e.target.value }))}
        />
      </Field>

      <div className="flex items-center justify-between gap-3 rounded border border-border/70 p-2">
        <div className="space-y-1">
          <Label className="text-xs text-muted-foreground">
            {t("chat.parameters.workflows.dialog.showInteractionClearOnAction")}
          </Label>
          <p className="text-xs text-muted-foreground/70">
            {t("chat.parameters.workflows.dialog.showInteractionClearOnActionDescription")}
          </p>
        </div>
        <Switch
          checked={clearOnAction}
          onCheckedChange={(checked) => onChange(serializeCurrent({ clearOnAction: checked }))}
        />
      </div>

      {!isSelection && !isInput && (
        <Field label={t("chat.parameters.workflows.dialog.showInteractionAction")}>
          <Input
            className="h-7 text-xs"
            placeholder={t("chat.parameters.workflows.dialog.showInteractionActionPlaceholder")}
            value={payloadAction}
            onChange={(e) => onChange(serializeCurrent({ action: e.target.value }))}
          />
        </Field>
      )}

      {isSelection && (
        <div className="space-y-2">
          <Field label={t("chat.parameters.workflows.dialog.showInteractionOptionsFrom")}>
            <Input
              className="h-7 text-xs"
              placeholder={t("chat.parameters.workflows.dialog.showInteractionOptionsFromPlaceholder")}
              value={optionsFromVar}
              onChange={(e) => onChange(serializeCurrent({ optionsFromVar: e.target.value }))}
            />
          </Field>
          {!optionsFromVar && (
            <Field label={t("chat.parameters.workflows.dialog.showInteractionOptions")}>
              <OptionsEditor
                options={options}
                onChangeOptions={(next) => onChange(serializeCurrent({ options: next }))}
              />
            </Field>
          )}
        </div>
      )}

      {isInput && (
        <Field label={t("chat.parameters.workflows.dialog.showInteractionPlaceholder")}>
          <Input
            className="h-7 text-xs"
            placeholder={t("chat.parameters.workflows.dialog.showInteractionPlaceholderPlaceholder")}
            value={placeholder}
            onChange={(e) => onChange(serializeCurrent({ placeholder: e.target.value }))}
          />
        </Field>
      )}
    </div>
  );
};
