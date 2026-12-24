import { useTranslation } from "react-i18next";
import { JsonEditor } from "@/components/ui/json-editor";
import { Label } from "@/components/ui/label";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { STRUCTURED_OUTPUT_MODE, type StructuredOutputMode } from "../parameters/structuredOutput/structuredOutput";
import {
  getStructuredOutputInvalidText,
  getStructuredOutputModeText,
} from "../parameters/structuredOutput/structuredOutputText";
import type { StructuredOutputSelection } from "../parameters/structuredOutput/useStructuredOutputSelection";

const MODE_ORDER: readonly StructuredOutputMode[] = [
  STRUCTURED_OUTPUT_MODE.DEFAULT,
  STRUCTURED_OUTPUT_MODE.JSON_OBJECT,
  STRUCTURED_OUTPUT_MODE.JSON_SCHEMA,
];

const isStructuredOutputMode = (value: string): value is StructuredOutputMode =>
  MODE_ORDER.some((mode) => mode === value);

/** Output format selector for the generation popover; the schema body is the only user-authored part. */
export const StructuredOutputSection = ({ selection }: { selection: StructuredOutputSelection }) => {
  const { t } = useTranslation();
  const { draft, resolution } = selection;
  const isSchemaMode = draft.mode === STRUCTURED_OUTPUT_MODE.JSON_SCHEMA;
  const invalidMessage =
    isSchemaMode && resolution.status === "invalid" ? getStructuredOutputInvalidText(resolution.reason, t) : null;

  return (
    <div className="space-y-2 py-2" data-testid="structured-output-section">
      <span id="structured-output-label" className="text-sm font-medium text-foreground">
        {t("chat.parameters.generation.structuredOutput.title")}
      </span>
      <RadioGroup
        aria-labelledby="structured-output-label"
        value={draft.mode}
        onValueChange={(value) => {
          if (isStructuredOutputMode(value)) selection.setMode(value);
        }}
      >
        {MODE_ORDER.map((mode) => (
          <div key={mode} className="flex items-center gap-2">
            <RadioGroupItem id={`structured-output-${mode}`} value={mode} />
            <Label htmlFor={`structured-output-${mode}`}>{getStructuredOutputModeText(mode, t)}</Label>
          </div>
        ))}
      </RadioGroup>
      {isSchemaMode ? (
        <div className="space-y-1">
          <span className="text-sm font-medium text-foreground">
            {t("chat.parameters.generation.structuredOutput.schemaLabel")}
          </span>
          <JsonEditor
            value={draft.schemaText}
            onChange={selection.setSchemaText}
            placeholder={t("chat.parameters.generation.structuredOutput.schemaPlaceholder")}
            ariaLabel={t("chat.parameters.generation.structuredOutput.schemaLabel")}
            isInvalid={invalidMessage !== null}
            describedBy={invalidMessage !== null ? "structured-output-schema-error" : undefined}
          />
          {invalidMessage !== null ? (
            <p id="structured-output-schema-error" role="alert" className="text-sm text-destructive">
              {invalidMessage}
            </p>
          ) : null}
        </div>
      ) : null}
      {draft.mode === STRUCTURED_OUTPUT_MODE.DEFAULT ? null : (
        <p className="text-xs text-muted-foreground">{t("chat.parameters.generation.structuredOutput.continueNote")}</p>
      )}
    </div>
  );
};
