import {
  type NumberParameterConfig,
  ParameterInput,
  type TextareaParameterConfig,
} from "@/features/chat/parameters/inputs/ParameterInput";
import { asObject, safeParse, serializePatch } from "./stepParamsEditorUtils";

interface Props {
  paramsJson: string;
  onChange: (json: string) => void;
}

/** UI initial value applied when the user enables history_message_count on a workflow step patch. */
const DEFAULT_HISTORY_MESSAGE_COUNT = 10;

const TEMPLATE_FIELDS: Array<{ key: string; labelKey: string; descriptionKey: string }> = [
  {
    key: "before_system",
    labelKey: "chat.parameters.prompt.templateFields.beforeSystem",
    descriptionKey: "chat.parameters.prompt.templateFields.beforeSystemDescription",
  },
  {
    key: "after_system",
    labelKey: "chat.parameters.prompt.templateFields.afterSystem",
    descriptionKey: "chat.parameters.prompt.templateFields.afterSystemDescription",
  },
  {
    key: "before_user",
    labelKey: "chat.parameters.prompt.templateFields.beforeUser",
    descriptionKey: "chat.parameters.prompt.templateFields.beforeUserDescription",
  },
  {
    key: "after_user",
    labelKey: "chat.parameters.prompt.templateFields.afterUser",
    descriptionKey: "chat.parameters.prompt.templateFields.afterUserDescription",
  },
  {
    key: "before_assistant",
    labelKey: "chat.parameters.prompt.templateFields.beforeAssistant",
    descriptionKey: "chat.parameters.prompt.templateFields.beforeAssistantDescription",
  },
];

export const SetChatPromptConfigForm = ({ paramsJson, onChange }: Props) => {
  const patch = asObject(asObject(safeParse(paramsJson)).patch);
  const template = asObject(patch.manual_prompt_template);

  const updatePatch = (newPatch: Record<string, unknown>) => {
    onChange(serializePatch(newPatch));
  };

  const updateTemplate = (key: string, value: string | undefined) => {
    const newTemplate = { ...template };
    if (value === undefined) {
      delete newTemplate[key];
    } else {
      newTemplate[key] = value;
    }
    const newPatch = { ...patch };
    if (Object.keys(newTemplate).length === 0) {
      delete newPatch.manual_prompt_template;
    } else {
      newPatch.manual_prompt_template = newTemplate;
    }
    updatePatch(newPatch);
  };

  // history_message_count
  const historyVisible = "history_message_count" in patch;
  const historyConfig: NumberParameterConfig = {
    key: "history_message_count",
    labelKey: "chat.parameters.workflows.dialog.historyMessageCount",
    descriptionKey: "chat.parameters.workflows.dialog.historyMessageCountDescription",
    visible: historyVisible,
    onToggleVisibility: () => {
      const newPatch = { ...patch };
      if (historyVisible) {
        delete newPatch.history_message_count;
      } else {
        newPatch.history_message_count = DEFAULT_HISTORY_MESSAGE_COUNT;
      }
      updatePatch(newPatch);
    },
    type: "number",
    value: typeof patch.history_message_count === "number" ? patch.history_message_count : undefined,
    onChange: (v) => {
      const newPatch = { ...patch };
      // null keeps the key in patch (field stays visible) when input is cleared
      newPatch.history_message_count = v ?? null;
      updatePatch(newPatch);
    },
    min: 0,
    step: 1,
    defaultValue: DEFAULT_HISTORY_MESSAGE_COUNT,
  };

  // manual_prompt_template fields
  const templateConfigs: TextareaParameterConfig[] = TEMPLATE_FIELDS.map(({ key, labelKey, descriptionKey }) => ({
    key,
    labelKey,
    descriptionKey,
    visible: key in template,
    onToggleVisibility: () => {
      if (key in template) {
        updateTemplate(key, undefined);
      } else {
        // Add the key with empty string to make it visible
        const newTemplate = { ...template, [key]: "" };
        updatePatch({ ...patch, manual_prompt_template: newTemplate });
      }
    },
    type: "textarea" as const,
    value: typeof template[key] === "string" ? template[key] : "",
    onChange: (value) => updateTemplate(key, value),
  }));

  return (
    <div className="space-y-2">
      <ParameterInput config={historyConfig} />
      {templateConfigs.map((config) => (
        <ParameterInput key={config.key} config={config} />
      ))}
    </div>
  );
};
