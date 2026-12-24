import { useTranslation } from "react-i18next";
import { Markdown } from "@/components/ui/markdown";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { toJsonCodeFence } from "./structuredOutputDisplay";

export const STRUCTURED_OUTPUT_VIEW = {
  FORMATTED: "formatted",
  RAW: "raw",
  SCHEMA: "schema",
} as const;

export type StructuredOutputView = (typeof STRUCTURED_OUTPUT_VIEW)[keyof typeof STRUCTURED_OUTPUT_VIEW];

const TRIGGER_CLASS_NAME = "touch-target px-2 py-0.5 text-xs";

/**
 * Tabs over one structured generation; raw text is the canonical content. While streaming, the
 * formatted tab is marked as provisional.
 */
export const StructuredOutputTabs = ({
  view,
  onViewChange,
  formattedText,
  rawText,
  schemaText,
  isProvisional,
}: {
  view: StructuredOutputView;
  onViewChange: (view: StructuredOutputView) => void;
  formattedText: string;
  rawText: string;
  /** Null when the generation recorded no schema; the Schema tab is then absent. */
  schemaText: string | null;
  isProvisional: boolean;
}) => {
  const { t } = useTranslation();
  const selectView = (value: string) => {
    const selected = Object.values(STRUCTURED_OUTPUT_VIEW).find((candidate) => candidate === value);
    if (selected) onViewChange(selected);
  };
  return (
    <Tabs value={view} onValueChange={selectView}>
      <TabsList
        className="p-0.5"
        aria-label={t("chat.structuredOutput.tabsLabel")}
        data-testid="structured-output-tabs"
      >
        <TabsTrigger className={TRIGGER_CLASS_NAME} value={STRUCTURED_OUTPUT_VIEW.FORMATTED}>
          {t("chat.structuredOutput.formattedTab")}
        </TabsTrigger>
        <TabsTrigger className={TRIGGER_CLASS_NAME} value={STRUCTURED_OUTPUT_VIEW.RAW}>
          {t("chat.structuredOutput.rawTab")}
        </TabsTrigger>
        {schemaText !== null && (
          <TabsTrigger className={TRIGGER_CLASS_NAME} value={STRUCTURED_OUTPUT_VIEW.SCHEMA}>
            {t("chat.structuredOutput.schemaTab")}
          </TabsTrigger>
        )}
      </TabsList>
      <TabsContent className="mt-1" value={STRUCTURED_OUTPUT_VIEW.FORMATTED}>
        {isProvisional && (
          <div role="status" data-testid="structured-output-provisional" className="text-xs text-muted-foreground">
            {t("chat.structuredOutput.provisionalHint")}
          </div>
        )}
        <Markdown isStreaming={isProvisional}>{toJsonCodeFence(formattedText)}</Markdown>
      </TabsContent>
      <TabsContent className="mt-1" value={STRUCTURED_OUTPUT_VIEW.RAW}>
        <div className="whitespace-pre-wrap break-words overflow-wrap-anywhere">{rawText}</div>
      </TabsContent>
      {schemaText !== null && (
        <TabsContent className="mt-1" value={STRUCTURED_OUTPUT_VIEW.SCHEMA}>
          <Markdown isStreaming={false}>{toJsonCodeFence(schemaText)}</Markdown>
        </TabsContent>
      )}
    </Tabs>
  );
};
