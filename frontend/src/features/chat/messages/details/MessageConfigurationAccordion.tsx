import { type ReactElement, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";

interface MessageConfigurationAccordionProps {
  chatParams: Record<string, unknown> | null;
  chatPromptConfig: Record<string, unknown> | null;
}

const formatConfigLabel = (key: string) => key.replaceAll(".", " · ").replaceAll("_", " ");

const renderNullOrUndefined = () => <span>-</span>;

const renderBoolean = (value: boolean, yesLabel: string, noLabel: string) => <span>{value ? yesLabel : noLabel}</span>;

const renderNumber = (value: number) => <span>{Number.isFinite(value) ? value.toLocaleString() : String(value)}</span>;

const renderString = (value: string) => {
  if (!value.trim().length) {
    return <span>-</span>;
  }
  if (value.includes("\n")) {
    return <pre className="whitespace-pre-wrap break-words bg-muted/40 rounded p-1 font-mono text-[10px]">{value}</pre>;
  }
  return <span className="break-words">{value}</span>;
};

const renderArrayItem = (item: unknown, yesLabel: string, noLabel: string): string => {
  if (item === null || item === undefined) {
    return "-";
  }
  if (typeof item === "boolean") {
    return item ? yesLabel : noLabel;
  }
  if (typeof item === "object") {
    return JSON.stringify(item);
  }
  return String(item);
};

const renderArray = (value: unknown[], yesLabel: string, noLabel: string) => {
  if (value.length === 0) {
    return <span>[]</span>;
  }
  const rendered = value.map((item) => renderArrayItem(item, yesLabel, noLabel)).join(", ");
  return <span className="break-words">{rendered}</span>;
};

const renderObject = (value: object) => (
  <pre className="whitespace-pre-wrap break-words bg-muted/40 rounded p-1 font-mono text-[10px]">
    {JSON.stringify(value, null, 2)}
  </pre>
);

const renderStructuredValue = (value: unknown, yesLabel: string, noLabel: string): ReactElement => {
  if (value === null || value === undefined) {
    return renderNullOrUndefined();
  }

  if (typeof value === "boolean") {
    return renderBoolean(value, yesLabel, noLabel);
  }

  if (typeof value === "number") {
    return renderNumber(value);
  }

  if (typeof value === "string") {
    return renderString(value);
  }

  if (Array.isArray(value)) {
    return renderArray(value, yesLabel, noLabel);
  }

  if (typeof value === "object") {
    return renderObject(value);
  }

  return <span>{String(value)}</span>;
};

const formatStructuredData = (value: unknown): string | null => {
  if (value === null || value === undefined) {
    return null;
  }
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return null;
  }
};

/**
 * Shows chat_params and chat_prompt_config in both detail and JSON views.
 */
export const MessageConfigurationAccordion = ({ chatParams, chatPromptConfig }: MessageConfigurationAccordionProps) => {
  const { t } = useTranslation();
  const [isJsonView, setIsJsonView] = useState(false);

  const chatParamsEntries = useMemo(
    () => (chatParams ? Object.entries(chatParams).filter(([, value]) => value !== null && value !== undefined) : []),
    [chatParams],
  );

  const chatPromptConfigEntries = useMemo(() => {
    if (!chatPromptConfig) {
      return [];
    }

    const entries: Array<{ key: string; value: unknown }> = [];

    if (chatPromptConfig.history_message_count !== undefined && chatPromptConfig.history_message_count !== null) {
      entries.push({ key: "history_message_count", value: chatPromptConfig.history_message_count });
    }

    if (chatPromptConfig.manual_prompt_template) {
      Object.entries(chatPromptConfig.manual_prompt_template)
        .filter(([, value]) => value !== undefined && value !== null && String(value).trim().length > 0)
        .forEach(([templateKey, value]) => {
          entries.push({ key: `manual_prompt_template.${templateKey}`, value });
        });
    }

    return entries;
  }, [chatPromptConfig]);

  const chatParamsDisplay = formatStructuredData(chatParams);
  const chatPromptConfigDisplay = formatStructuredData(chatPromptConfig);

  if (!chatParams && !chatPromptConfig) {
    return null;
  }

  const yesLabel = t("chat.messageDetails.yes");
  const noLabel = t("chat.messageDetails.no");

  return (
    <div className="text-xs space-y-1 pt-2 border-t border-border">
      <div className="flex items-center justify-between">
        <div className="text-[10px] font-semibold text-muted-foreground uppercase tracking-wider mb-1">
          {t("chat.messageDetails.configuration")}
        </div>
        <Button
          variant="ghost"
          size="sm"
          className="h-6 px-2 text-[10px]"
          onClick={() => setIsJsonView((prev) => !prev)}
        >
          {isJsonView ? t("chat.messageDetails.viewDetails") : t("chat.messageDetails.viewJson")}
        </Button>
      </div>
      {!isJsonView ? (
        <div className="space-y-2">
          <div className="grid grid-cols-[100px_1fr] gap-x-2">
            <span className="font-medium">{t("chat.messageDetails.chatParams")}:</span>
            {chatParamsEntries.length > 0 ? (
              <div className="space-y-1 text-muted-foreground">
                {chatParamsEntries.map(([key, value]) => (
                  <div key={key} className="grid grid-cols-[140px_1fr] gap-x-2">
                    <span className="text-[10px] uppercase tracking-wider text-muted-foreground/80">
                      {formatConfigLabel(key)}
                    </span>
                    <div className="break-words">{renderStructuredValue(value, yesLabel, noLabel)}</div>
                  </div>
                ))}
              </div>
            ) : (
              <span className="text-muted-foreground">-</span>
            )}
          </div>
          <div className="grid grid-cols-[100px_1fr] gap-x-2">
            <span className="font-medium">{t("chat.messageDetails.chatPromptConfig")}:</span>
            {chatPromptConfigEntries.length > 0 ? (
              <div className="space-y-1 text-muted-foreground">
                {chatPromptConfigEntries.map(({ key, value }) => (
                  <div key={key} className="grid grid-cols-[140px_1fr] gap-x-2">
                    <span className="text-[10px] uppercase tracking-wider text-muted-foreground/80">
                      {formatConfigLabel(key)}
                    </span>
                    <div className="break-words">{renderStructuredValue(value, yesLabel, noLabel)}</div>
                  </div>
                ))}
              </div>
            ) : (
              <span className="text-muted-foreground">-</span>
            )}
          </div>
        </div>
      ) : (
        <div className="space-y-2">
          <div className="grid grid-cols-[100px_1fr] gap-x-2">
            <span className="font-medium">{t("chat.messageDetails.chatParams")}:</span>
            {chatParamsDisplay ? (
              <pre className="text-muted-foreground bg-muted/60 border border-border/40 rounded p-2 font-mono text-[10px] whitespace-pre-wrap break-words overflow-auto max-h-48">
                {chatParamsDisplay}
              </pre>
            ) : (
              <span className="text-muted-foreground">-</span>
            )}
          </div>
          <div className="grid grid-cols-[100px_1fr] gap-x-2">
            <span className="font-medium">{t("chat.messageDetails.chatPromptConfig")}:</span>
            {chatPromptConfigDisplay ? (
              <pre className="text-muted-foreground bg-muted/60 border border-border/40 rounded p-2 font-mono text-[10px] whitespace-pre-wrap break-words overflow-auto max-h-48">
                {chatPromptConfigDisplay}
              </pre>
            ) : (
              <span className="text-muted-foreground">-</span>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
