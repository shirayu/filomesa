import { useTranslation } from "react-i18next";
import type { Message } from "@/types/chat";
import { GENERATION_OUTCOME, resolveGenerationOutcome } from "../generationOutcome";

/** Subdued badge that tells an interrupted or failed answer apart from a completed one. */
export const MessageGenerationOutcomeBadge = ({ message }: { message: Message }) => {
  const { t } = useTranslation();
  const outcome = resolveGenerationOutcome(message);
  if (outcome === null) return null;

  return (
    <div className="mt-1 flex justify-end">
      <span
        role="status"
        data-testid="generation-outcome-badge"
        className="inline-flex h-5 items-center rounded border border-border/60 bg-muted/40 px-1.5 text-[10px] text-muted-foreground"
      >
        {outcome === GENERATION_OUTCOME.FAILED
          ? t("chat.generationOutcome.failed")
          : t("chat.generationOutcome.interrupted")}
      </span>
    </div>
  );
};
