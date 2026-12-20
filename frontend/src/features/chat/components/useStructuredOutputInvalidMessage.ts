import { useTranslation } from "react-i18next";
import { getStructuredOutputInvalidText } from "@/features/chat/parameters/structuredOutput/structuredOutputText";
import type { StructuredOutputSelection } from "@/features/chat/parameters/structuredOutput/useStructuredOutputSelection";

/** Reason text when the structured output input cannot become a valid response_format. */
export const useStructuredOutputInvalidMessage = (selection?: StructuredOutputSelection): string | undefined => {
  const { t } = useTranslation();
  const resolution = selection?.resolution;
  return resolution?.status === "invalid" ? getStructuredOutputInvalidText(resolution.reason, t) : undefined;
};
