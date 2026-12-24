import { useTranslation } from "react-i18next";

/** Subdued notice shown when a structured generation could not be read as complete JSON. */
export const StructuredOutputUnparseableNotice = () => {
  const { t } = useTranslation();
  return (
    <div role="status" data-testid="structured-output-unparseable" className="mt-2 text-xs text-muted-foreground">
      {t("chat.structuredOutput.unparseable")}
    </div>
  );
};
