import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";

export const STRUCTURED_OUTPUT_VIEW = {
  FORMATTED: "formatted",
  RAW: "raw",
} as const;

export type StructuredOutputView = (typeof STRUCTURED_OUTPUT_VIEW)[keyof typeof STRUCTURED_OUTPUT_VIEW];

/** Toggle between the formatted JSON view and the raw text; raw text is the canonical content. */
export const StructuredOutputViewToggle = ({
  view,
  onViewChange,
}: {
  view: StructuredOutputView;
  onViewChange: (view: StructuredOutputView) => void;
}) => {
  const { t } = useTranslation();
  const showingFormatted = view === STRUCTURED_OUTPUT_VIEW.FORMATTED;
  return (
    <div className="mb-1 flex flex-wrap items-center gap-x-2 text-xs text-muted-foreground">
      <span data-testid="structured-output-hint">
        {showingFormatted ? t("chat.structuredOutput.formattedHint") : t("chat.structuredOutput.rawHint")}
      </span>
      <Button
        type="button"
        variant="link"
        size="sm"
        className="h-auto p-0 text-xs"
        data-testid="structured-output-toggle"
        onClick={() => onViewChange(showingFormatted ? STRUCTURED_OUTPUT_VIEW.RAW : STRUCTURED_OUTPUT_VIEW.FORMATTED)}
      >
        {showingFormatted ? t("chat.structuredOutput.showRaw") : t("chat.structuredOutput.showFormatted")}
      </Button>
    </div>
  );
};

/** Subdued notice shown when a structured generation could not be read as complete JSON. */
export const StructuredOutputUnparseableNotice = () => {
  const { t } = useTranslation();
  return (
    <div role="status" data-testid="structured-output-unparseable" className="mt-2 text-xs text-muted-foreground">
      {t("chat.structuredOutput.unparseable")}
    </div>
  );
};

/** Marks the streaming structured view as provisional; the raw text stays the canonical output. */
export const StructuredOutputProvisionalHeader = ({
  view,
  onViewChange,
}: {
  view: StructuredOutputView;
  onViewChange: (view: StructuredOutputView) => void;
}) => {
  const { t } = useTranslation();
  const showingFormatted = view === STRUCTURED_OUTPUT_VIEW.FORMATTED;
  return (
    <div className="mb-1 flex flex-wrap items-center gap-x-2 text-xs text-muted-foreground">
      <span role="status" data-testid="structured-output-provisional">
        {showingFormatted ? t("chat.structuredOutput.provisionalHint") : t("chat.structuredOutput.rawHint")}
      </span>
      <Button
        type="button"
        variant="link"
        size="sm"
        className="h-auto p-0 text-xs"
        data-testid="structured-output-toggle"
        onClick={() => onViewChange(showingFormatted ? STRUCTURED_OUTPUT_VIEW.RAW : STRUCTURED_OUTPUT_VIEW.FORMATTED)}
      >
        {showingFormatted ? t("chat.structuredOutput.showRaw") : t("chat.structuredOutput.showFormatted")}
      </Button>
    </div>
  );
};
