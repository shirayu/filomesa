import type { TFunction } from "i18next";
import {
  STRUCTURED_OUTPUT_MODE,
  type StructuredOutputInvalidReason,
  type StructuredOutputMode,
} from "./structuredOutput";

export const getStructuredOutputInvalidText = (reason: StructuredOutputInvalidReason, t: TFunction): string => {
  switch (reason) {
    case "schemaEmpty":
      return t("chat.parameters.generation.structuredOutput.invalid.schemaEmpty");
    case "schemaNotJson":
      return t("chat.parameters.generation.structuredOutput.invalid.schemaNotJson");
    case "schemaNotObject":
      return t("chat.parameters.generation.structuredOutput.invalid.schemaNotObject");
    case "schemaInvalid":
      return t("chat.parameters.generation.structuredOutput.invalid.schemaInvalid");
  }
};

export const getStructuredOutputModeText = (mode: StructuredOutputMode, t: TFunction): string => {
  switch (mode) {
    case STRUCTURED_OUTPUT_MODE.DEFAULT:
      return t("chat.parameters.generation.structuredOutput.mode.default");
    case STRUCTURED_OUTPUT_MODE.JSON_OBJECT:
      return t("chat.parameters.generation.structuredOutput.mode.jsonObject");
    case STRUCTURED_OUTPUT_MODE.JSON_SCHEMA:
      return t("chat.parameters.generation.structuredOutput.mode.jsonSchema");
  }
};

export const getContinueUnavailableText = (kind: "composer" | "message", t: TFunction): string =>
  kind === "composer"
    ? t("chat.parameters.generation.structuredOutput.continueUnavailable.composer")
    : t("chat.parameters.generation.structuredOutput.continueUnavailable.message");
