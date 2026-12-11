import { ModelCapabilityDisplay } from "@/components/ModelCapabilityDisplay";

export const DecisionOutputNotice = ({ t }: { t: (key: string) => string }) => (
  <>
    <ModelCapabilityDisplay capability="decision_output" support="supported" t={t} showSupportedMark />
    <span className="text-xs text-muted-foreground">{t("models.details.decisionOutputNotice")}</span>
  </>
);
