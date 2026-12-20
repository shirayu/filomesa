import { useId } from "react";
import { useTranslation } from "react-i18next";
import { Label } from "@/components/ui/label";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Textarea } from "@/components/ui/textarea";
import { STRUCTURED_OUTPUT_MODE, type StructuredOutputMode } from "../parameters/structuredOutput/structuredOutput";
import type { StructuredOutputSelection } from "../parameters/structuredOutput/useStructuredOutputSelection";

const MODE_ORDER: readonly StructuredOutputMode[] = [
  STRUCTURED_OUTPUT_MODE.DEFAULT,
  STRUCTURED_OUTPUT_MODE.JSON_OBJECT,
  STRUCTURED_OUTPUT_MODE.JSON_SCHEMA,
];

const MODE_LABEL_KEYS: Record<StructuredOutputMode, string> = {
  [STRUCTURED_OUTPUT_MODE.DEFAULT]: "chat.parameters.generation.structuredOutput.mode.default",
  [STRUCTURED_OUTPUT_MODE.JSON_OBJECT]: "chat.parameters.generation.structuredOutput.mode.jsonObject",
  [STRUCTURED_OUTPUT_MODE.JSON_SCHEMA]: "chat.parameters.generation.structuredOutput.mode.jsonSchema",
};

const isStructuredOutputMode = (value: string): value is StructuredOutputMode =>
  MODE_ORDER.some((mode) => mode === value);

/** Output format selector for the generation popover; the schema body is the only user-authored part. */
export const StructuredOutputSection = ({ selection }: { selection: StructuredOutputSelection }) => {
  const { t } = useTranslation();
  const baseId = useId();
  const { draft, resolution } = selection;
  const schemaId = `${baseId}-schema`;
  const errorId = `${baseId}-schema-error`;
  const isSchemaMode = draft.mode === STRUCTURED_OUTPUT_MODE.JSON_SCHEMA;
  const invalidMessage =
    isSchemaMode && resolution.status === "invalid"
      ? t(`chat.parameters.generation.structuredOutput.invalid.${resolution.reason}`)
      : null;

  return (
    <div className="space-y-2 py-2" data-testid="structured-output-section">
      <span id={`${baseId}-label`} className="text-sm font-medium text-foreground">
        {t("chat.parameters.generation.structuredOutput.title")}
      </span>
      <RadioGroup
        aria-labelledby={`${baseId}-label`}
        value={draft.mode}
        onValueChange={(value) => {
          if (isStructuredOutputMode(value)) selection.setMode(value);
        }}
      >
        {MODE_ORDER.map((mode) => (
          <div key={mode} className="flex items-center gap-2">
            <RadioGroupItem id={`${baseId}-${mode}`} value={mode} />
            <Label htmlFor={`${baseId}-${mode}`}>{t(MODE_LABEL_KEYS[mode])}</Label>
          </div>
        ))}
      </RadioGroup>
      {isSchemaMode ? (
        <div className="space-y-1">
          <Label htmlFor={schemaId}>{t("chat.parameters.generation.structuredOutput.schemaLabel")}</Label>
          <Textarea
            id={schemaId}
            value={draft.schemaText}
            onChange={(event) => selection.setSchemaText(event.target.value)}
            placeholder={t("chat.parameters.generation.structuredOutput.schemaPlaceholder")}
            spellCheck={false}
            className="min-h-[120px] font-mono text-xs"
            aria-invalid={invalidMessage !== null}
            aria-describedby={invalidMessage !== null ? errorId : undefined}
          />
          {invalidMessage !== null ? (
            <p id={errorId} role="alert" className="text-sm text-destructive">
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
