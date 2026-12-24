import { RotateCcw, Settings } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import {
  type NumberParameterConfig,
  ParameterInput,
  type TextareaParameterConfig,
} from "@/features/chat/parameters/inputs/ParameterInput";
import { CHAT_PARAM_CONSTRAINTS } from "@/types/api/contracts.gen";
import { CHAT_PARAM_FORM_HINTS } from "../chatParamFormHints";
import { asObject, asOptionalObject, safeParse, serializePatch } from "./stepParamsEditorUtils";

interface Props {
  paramsJson: string;
  onChange: (json: string) => void;
}

const NUMBER_FIELDS: Array<{
  key: string;
  labelKey: string;
  descriptionKey: string;
  min?: number;
  max?: number;
  step: number;
  defaultValue?: number;
}> = [
  {
    key: "temperature",
    labelKey: "chat.parameters.temperature",
    descriptionKey: "chat.parameters.temperatureDescription",
    min: CHAT_PARAM_CONSTRAINTS.temperature.min,
    max: CHAT_PARAM_CONSTRAINTS.temperature.max,
    step: CHAT_PARAM_FORM_HINTS.temperature.step,
    defaultValue: CHAT_PARAM_FORM_HINTS.temperature.defaultValue,
  },
  {
    key: "max_completion_tokens",
    labelKey: "chat.parameters.maxCompletionTokens",
    descriptionKey: "chat.parameters.maxCompletionTokensDescription",
    min: CHAT_PARAM_CONSTRAINTS.max_completion_tokens.min,
    max: CHAT_PARAM_FORM_HINTS.max_completion_tokens.inputMax,
    step: CHAT_PARAM_FORM_HINTS.max_completion_tokens.step,
    defaultValue: CHAT_PARAM_FORM_HINTS.max_completion_tokens.defaultValue,
  },
  {
    key: "top_p",
    labelKey: "chat.parameters.topP",
    descriptionKey: "chat.parameters.topPDescription",
    min: CHAT_PARAM_CONSTRAINTS.top_p.min,
    max: CHAT_PARAM_CONSTRAINTS.top_p.max,
    step: CHAT_PARAM_FORM_HINTS.top_p.step,
    defaultValue: CHAT_PARAM_FORM_HINTS.top_p.defaultValue,
  },
  {
    key: "frequency_penalty",
    labelKey: "chat.parameters.frequencyPenalty",
    descriptionKey: "chat.parameters.frequencyPenaltyDescription",
    min: CHAT_PARAM_CONSTRAINTS.frequency_penalty.min,
    max: CHAT_PARAM_CONSTRAINTS.frequency_penalty.max,
    step: CHAT_PARAM_FORM_HINTS.frequency_penalty.step,
    defaultValue: CHAT_PARAM_FORM_HINTS.frequency_penalty.defaultValue,
  },
  {
    key: "presence_penalty",
    labelKey: "chat.parameters.presencePenalty",
    descriptionKey: "chat.parameters.presencePenaltyDescription",
    min: CHAT_PARAM_CONSTRAINTS.presence_penalty.min,
    max: CHAT_PARAM_CONSTRAINTS.presence_penalty.max,
    step: CHAT_PARAM_FORM_HINTS.presence_penalty.step,
    defaultValue: CHAT_PARAM_FORM_HINTS.presence_penalty.defaultValue,
  },
  {
    key: "n",
    labelKey: "chat.parameters.n",
    descriptionKey: "chat.parameters.nDescription",
    min: CHAT_PARAM_CONSTRAINTS.n.min,
    max: CHAT_PARAM_FORM_HINTS.n.inputMax,
    step: CHAT_PARAM_FORM_HINTS.n.step,
    defaultValue: CHAT_PARAM_FORM_HINTS.n.defaultValue,
  },
  { key: "seed", labelKey: "chat.parameters.seed", descriptionKey: "chat.parameters.seedDescription", step: 1 },
  {
    key: "top_logprobs",
    labelKey: "chat.parameters.topLogprobs",
    descriptionKey: "chat.parameters.topLogprobsDescription",
    min: CHAT_PARAM_CONSTRAINTS.top_logprobs.min,
    max: CHAT_PARAM_CONSTRAINTS.top_logprobs.max,
    step: CHAT_PARAM_FORM_HINTS.top_logprobs.step,
    defaultValue: CHAT_PARAM_FORM_HINTS.top_logprobs.defaultValue,
  },
];

export const SetChatParamsForm = ({ paramsJson, onChange }: Props) => {
  const { t } = useTranslation();
  const patch = asObject(asObject(safeParse(paramsJson)).patch);

  const updatePatch = (key: string, value: unknown) => {
    const newPatch = { ...patch };
    if (value === undefined) {
      delete newPatch[key];
    } else {
      newPatch[key] = value;
    }
    onChange(serializePatch(newPatch));
  };

  const toggleKey = (key: string, defaultValue?: unknown) => {
    const newPatch = { ...patch };
    if (key in patch) {
      delete newPatch[key];
    } else {
      // null preserves the key in JSON serialization so `key in patch` stays true
      newPatch[key] = defaultValue !== undefined ? defaultValue : null;
    }
    onChange(serializePatch(newPatch));
  };

  // logprobs state
  const logprobsVisible = "logprobs" in patch;
  const logprobsValue = patch.logprobs === true;

  // logit_bias state
  const logitBiasVisible = "logit_bias" in patch;
  // Holds the typed text, which is not valid JSON while the object is being written.
  const [logitBiasDraft, setLogitBiasDraft] = useState<string | null>(null);
  const logitBiasStr =
    logitBiasDraft ??
    (patch.logit_bias !== undefined && patch.logit_bias !== null ? JSON.stringify(patch.logit_bias) : "");
  const isLogitBiasInvalid = logitBiasDraft !== null && asOptionalObject(safeParse(logitBiasDraft)) === null;

  return (
    <div className="space-y-2">
      {/* Number fields via ParameterInput */}
      {NUMBER_FIELDS.map((field) => {
        const isVisible = field.key in patch;
        const fieldValue = patch[field.key];
        const config: NumberParameterConfig = {
          key: field.key,
          labelKey: field.labelKey,
          descriptionKey: field.descriptionKey,
          visible: isVisible,
          onToggleVisibility: () => toggleKey(field.key, field.defaultValue),
          type: "number",
          value: typeof fieldValue === "number" ? fieldValue : undefined,
          onChange: (v) => updatePatch(field.key, v ?? null),
          min: field.min,
          max: field.max,
          step: field.step,
          defaultValue: field.defaultValue,
        };
        return <ParameterInput key={field.key} config={config} />;
      })}

      {/* logprobs – boolean with gear pattern */}
      <div className="grid gap-2">
        <div className="flex items-center gap-2">
          <Label
            className={`flex-1 ${!logprobsVisible ? "cursor-pointer hover:bg-accent/90 hover:rounded-md hover:pr-2 hover:py-1" : ""}`}
            onClick={() => {
              if (!logprobsVisible) toggleKey("logprobs", CHAT_PARAM_FORM_HINTS.logprobs.defaultValue);
            }}
          >
            {t("chat.parameters.logprobs")}
          </Label>
          {logprobsVisible && (
            <div className="flex items-center gap-2">
              <Checkbox
                checked={logprobsValue}
                onCheckedChange={(checked) => {
                  if (checked === "indeterminate") return;
                  updatePatch("logprobs", checked);
                }}
              />
            </div>
          )}
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            onClick={() => toggleKey("logprobs", CHAT_PARAM_FORM_HINTS.logprobs.defaultValue)}
            aria-label={
              logprobsVisible
                ? t("chat.parameters.resetParameter", { name: t("chat.parameters.logprobs") })
                : t("chat.parameters.showParameter", { name: t("chat.parameters.logprobs") })
            }
          >
            {logprobsVisible ? <RotateCcw className="h-4 w-4" /> : <Settings className="h-4 w-4" />}
          </Button>
        </div>
        {logprobsVisible && <p className="text-xs text-muted-foreground">{t("chat.parameters.logprobsDescription")}</p>}
      </div>

      {/* logit_bias – textarea via ParameterInput */}
      {(() => {
        const config: TextareaParameterConfig = {
          key: "logit_bias",
          labelKey: "chat.parameters.logitBias",
          descriptionKey: "chat.parameters.logitBiasDescription",
          visible: logitBiasVisible,
          onToggleVisibility: () => {
            setLogitBiasDraft(null);
            toggleKey("logit_bias", {});
          },
          type: "textarea",
          value: logitBiasStr,
          onChange: (value) => {
            if (value.trim() === "") {
              setLogitBiasDraft(null);
              updatePatch("logit_bias", undefined);
              return;
            }
            setLogitBiasDraft(value);
            const parsed = asOptionalObject(safeParse(value));
            if (parsed !== null) updatePatch("logit_bias", parsed);
          },
          placeholder: "chat.parameters.logitBiasPlaceholder",
        };
        return <ParameterInput config={config} />;
      })()}
      {isLogitBiasInvalid ? (
        <p role="alert" className="text-xs text-destructive">
          {t("chat.parameters.workflows.dialog.logitBiasInvalid")}
        </p>
      ) : null}
    </div>
  );
};
