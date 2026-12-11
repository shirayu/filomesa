import { useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import { type GenerateMultipleTitlesVariables, useGenerateMultipleTitles } from "./useChatSessionTitleQueries";

/**
 * Owns the AbortController and progress of manual title candidate generation.
 * Stop is a client-side abort: it hides progress at once, reports nothing, and drops the late result,
 * while the mutation may stay pending until a model start or lease settles in the background.
 */
export const useTitleCandidateGeneration = () => {
  const { t } = useTranslation();
  const { handleError } = useApiErrorHandler("chat");
  const { mutate, isPending } = useGenerateMultipleTitles();
  const [isStopped, setIsStopped] = useState(false);
  const controllerRef = useRef<AbortController | null>(null);

  const generate = (
    variables: Omit<GenerateMultipleTitlesVariables, "signal">,
    onTitles: (titles: string[]) => void,
  ) => {
    const controller = new AbortController();
    controllerRef.current = controller;
    setIsStopped(false);
    mutate(
      { ...variables, signal: controller.signal },
      {
        onSuccess: (titles) => {
          if (!controller.signal.aborted) onTitles(titles);
        },
        onError: (error) => {
          if (controller.signal.aborted) return;
          handleError(error, t("chat.sessions.titleGenerateError"), "chat-title-generate-multiple", "client-coded");
        },
      },
    );
  };

  const stop = () => {
    controllerRef.current?.abort();
    controllerRef.current = null;
    setIsStopped(true);
  };

  return { generate, stop, isGenerating: isPending && !isStopped };
};
