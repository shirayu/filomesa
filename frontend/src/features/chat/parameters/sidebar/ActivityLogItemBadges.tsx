import { useTranslation } from "react-i18next";

export type OutcomeValue = "success" | "fail" | "stopped";

export const OutcomeBadge = ({ outcome }: { outcome: OutcomeValue }) => {
  const { t } = useTranslation();
  if (outcome === "fail") {
    return (
      <span className="rounded bg-destructive/10 px-1.5 py-0.5 text-xs font-semibold text-destructive">
        {t("chat.parameters.workflows.debug.outcomeFail")}
      </span>
    );
  }
  if (outcome === "stopped") {
    return (
      <span className="rounded bg-amber-100/60 px-1.5 py-0.5 text-xs font-medium text-amber-600 dark:bg-amber-950/30">
        {t("chat.parameters.workflows.debug.outcomeStopped")}
      </span>
    );
  }
  return (
    <span className="rounded bg-emerald-100/60 px-1.5 py-0.5 text-xs font-medium text-emerald-600 dark:bg-emerald-950/30">
      {t("chat.parameters.workflows.debug.outcomeOk")}
    </span>
  );
};

export const KindBadge = ({ kind }: { kind: "workflow" | "workflow_interaction" | "error" }) => (
  <span className="rounded bg-muted px-1.5 py-0.5 font-mono text-xs text-muted-foreground">{kind}</span>
);
