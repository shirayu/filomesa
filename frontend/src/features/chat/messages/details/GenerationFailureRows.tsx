import { Fragment } from "react";
import { useTranslation } from "react-i18next";
import { GENERATION_FAILURE_SOURCE } from "@/types/api/contracts.gen";
import type { GenerationFailure } from "@/types/api/types.gen";

/** Label/value cells of a recorded failure for a two-column grid. Observations that were not recorded are omitted. */
export const GenerationFailureRows = ({ failure }: { failure: GenerationFailure }) => {
  const { t } = useTranslation();
  const rows = [
    { label: t("chat.messageDetails.failureErrorCode"), value: failure.error_code ? t(failure.error_code) : null },
    { label: t("chat.messageDetails.failurePhase"), value: failure.phase },
    { label: t("chat.messageDetails.failureErrorId"), value: failure.error_id },
  ];

  return (
    <>
      <span className="font-medium">{t("chat.messageDetails.failureSource")}:</span>
      <span className="text-muted-foreground">
        {failure.source === GENERATION_FAILURE_SOURCE.SERVER_OBSERVED
          ? t("chat.messageDetails.failureServerObserved")
          : t("chat.messageDetails.failureClientReported")}
      </span>
      {rows
        .filter((row) => row.value)
        .map((row) => (
          <Fragment key={row.label}>
            <span className="font-medium">{row.label}:</span>
            <span className="text-muted-foreground font-mono text-[10px] break-all">{row.value}</span>
          </Fragment>
        ))}
    </>
  );
};
