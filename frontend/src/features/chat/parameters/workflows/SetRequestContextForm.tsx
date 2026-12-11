import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { asObject, safeParse } from "./stepParamsEditorUtils";

interface Props {
  paramsJson: string;
  onChange: (json: string) => void;
}

interface RequestContextDraftState {
  requestMessagesEnabled: boolean;
  requestMessagesText: string;
  chatParamsEnabled: boolean;
  chatParamsText: string;
  chatPromptConfigEnabled: boolean;
  chatPromptConfigText: string;
}

const parseParamsJson = (paramsJson: string): RequestContextDraftState => {
  const parsed = asObject(safeParse(paramsJson));
  return {
    requestMessagesEnabled: Object.hasOwn(parsed, "request_messages"),
    requestMessagesText: Array.isArray(parsed.request_messages)
      ? JSON.stringify(parsed.request_messages, null, 2)
      : "[]",
    chatParamsEnabled: Object.hasOwn(parsed, "chat_params"),
    chatParamsText: Object.hasOwn(parsed, "chat_params") ? JSON.stringify(parsed.chat_params ?? {}, null, 2) : "{}",
    chatPromptConfigEnabled: Object.hasOwn(parsed, "chat_prompt_config"),
    chatPromptConfigText: Object.hasOwn(parsed, "chat_prompt_config")
      ? JSON.stringify(parsed.chat_prompt_config ?? {}, null, 2)
      : "{}",
  };
};

const serialize = (state: RequestContextDraftState): string | null => {
  const next: Record<string, unknown> = {};

  if (state.requestMessagesEnabled) {
    const parsed = safeParse(state.requestMessagesText);
    if (!Array.isArray(parsed)) {
      return null;
    }
    next.request_messages = parsed;
  }

  if (state.chatParamsEnabled) {
    const parsed = safeParse(state.chatParamsText);
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      return null;
    }
    next.chat_params = parsed;
  }

  if (state.chatPromptConfigEnabled) {
    const parsed = safeParse(state.chatPromptConfigText);
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      return null;
    }
    next.chat_prompt_config = parsed;
  }

  return Object.keys(next).length > 0 ? JSON.stringify(next, null, 2) : "";
};

const isValidJsonArray = (value: string): boolean => Array.isArray(safeParse(value));

const isValidJsonObject = (value: string): boolean => {
  const parsed = safeParse(value);
  return parsed !== null && parsed !== undefined && typeof parsed === "object" && !Array.isArray(parsed);
};

const JsonSection = ({
  label,
  description,
  enabled,
  value,
  placeholder,
  error,
  onToggle,
  onValueChange,
}: {
  label: string;
  description: string;
  enabled: boolean;
  value: string;
  placeholder: string;
  error: string | null;
  onToggle: (checked: boolean) => void;
  onValueChange: (next: string) => void;
}) => (
  <div className="space-y-2 rounded border border-border/70 p-2">
    <div className="flex items-center justify-between gap-3">
      <div className="space-y-1">
        <Label className="text-xs text-muted-foreground">{label}</Label>
        <p className="text-xs text-muted-foreground/70">{description}</p>
      </div>
      <Switch checked={enabled} onCheckedChange={onToggle} />
    </div>
    {enabled && (
      <div className="space-y-1">
        <Textarea
          className="min-h-[96px] font-mono text-xs"
          value={value}
          placeholder={placeholder}
          onChange={(event) => onValueChange(event.target.value)}
        />
        {error ? <p className="text-xs text-destructive">{error}</p> : null}
      </div>
    )}
  </div>
);

export const SetRequestContextForm = ({ paramsJson, onChange }: Props) => {
  const { t } = useTranslation();
  const [state, setState] = useState<RequestContextDraftState>(() => parseParamsJson(paramsJson));

  useEffect(() => {
    setState(parseParamsJson(paramsJson));
  }, [paramsJson]);

  const requestMessagesError =
    state.requestMessagesEnabled && !isValidJsonArray(state.requestMessagesText)
      ? t("chat.parameters.workflows.dialog.requestContextRequestMessagesInvalid")
      : null;
  const chatParamsError =
    state.chatParamsEnabled && !isValidJsonObject(state.chatParamsText)
      ? t("chat.parameters.workflows.dialog.requestContextChatParamsInvalid")
      : null;
  const chatPromptConfigError =
    state.chatPromptConfigEnabled && !isValidJsonObject(state.chatPromptConfigText)
      ? t("chat.parameters.workflows.dialog.requestContextChatPromptConfigInvalid")
      : null;

  const updateState = (updater: (prev: RequestContextDraftState) => RequestContextDraftState) => {
    setState((prev) => {
      const next = updater(prev);
      const nextSerialized = serialize(next);
      if (nextSerialized !== null) {
        onChange(nextSerialized);
      }
      return next;
    });
  };

  return (
    <div className="space-y-3">
      <JsonSection
        label={t("chat.parameters.workflows.dialog.requestContextRequestMessages")}
        description={t("chat.parameters.workflows.dialog.requestContextRequestMessagesDescription")}
        enabled={state.requestMessagesEnabled}
        value={state.requestMessagesText}
        placeholder={t("chat.parameters.workflows.dialog.requestContextRequestMessagesPlaceholder")}
        error={requestMessagesError}
        onToggle={(checked) =>
          updateState((prev) => ({
            ...prev,
            requestMessagesEnabled: checked,
            requestMessagesText: checked ? prev.requestMessagesText : "[]",
          }))
        }
        onValueChange={(next) => updateState((prev) => ({ ...prev, requestMessagesText: next }))}
      />
      <JsonSection
        label={t("chat.parameters.workflows.dialog.requestContextChatParams")}
        description={t("chat.parameters.workflows.dialog.requestContextChatParamsDescription")}
        enabled={state.chatParamsEnabled}
        value={state.chatParamsText}
        placeholder={t("chat.parameters.workflows.dialog.requestContextChatParamsPlaceholder")}
        error={chatParamsError}
        onToggle={(checked) =>
          updateState((prev) => ({
            ...prev,
            chatParamsEnabled: checked,
            chatParamsText: checked ? prev.chatParamsText : "{}",
          }))
        }
        onValueChange={(next) => updateState((prev) => ({ ...prev, chatParamsText: next }))}
      />
      <JsonSection
        label={t("chat.parameters.workflows.dialog.requestContextChatPromptConfig")}
        description={t("chat.parameters.workflows.dialog.requestContextChatPromptConfigDescription")}
        enabled={state.chatPromptConfigEnabled}
        value={state.chatPromptConfigText}
        placeholder={t("chat.parameters.workflows.dialog.requestContextChatPromptConfigPlaceholder")}
        error={chatPromptConfigError}
        onToggle={(checked) =>
          updateState((prev) => ({
            ...prev,
            chatPromptConfigEnabled: checked,
            chatPromptConfigText: checked ? prev.chatPromptConfigText : "{}",
          }))
        }
        onValueChange={(next) => updateState((prev) => ({ ...prev, chatPromptConfigText: next }))}
      />
    </div>
  );
};
