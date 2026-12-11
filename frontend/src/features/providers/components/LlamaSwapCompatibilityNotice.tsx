import type { TFunction } from "i18next";
import { useTranslation } from "react-i18next";
import { InlineNotice } from "@/components/layout/body";
import type { LlamaSwapCompatibility, LlamaSwapEligibility, LlamaSwapEligibilityReason } from "@/types/api/types.gen";

type Translate = TFunction;
type Values = { version: string; minimum: string };

const eligibilityText = (t: Translate, eligibility: LlamaSwapEligibility, values: Values): string => {
  switch (eligibility) {
    case "supported":
      return t("providers.connectionCheck.compatibility.supported", values);
    case "unsupported":
      return t("providers.connectionCheck.compatibility.unsupported", values);
    case "unknown":
      return t("providers.connectionCheck.compatibility.unknown", values);
  }
};

const reasonText = (t: Translate, reason: LlamaSwapEligibilityReason, values: Values): string => {
  switch (reason) {
    case "below_minimum":
      return t("providers.connectionCheck.compatibility.reasons.below_minimum", values);
    case "version_missing":
      return t("providers.connectionCheck.compatibility.reasons.version_missing", values);
    case "version_unparseable":
      return t("providers.connectionCheck.compatibility.reasons.version_unparseable", values);
    case "version_timeout":
      return t("providers.connectionCheck.compatibility.reasons.version_timeout", values);
    case "version_upstream_unavailable":
      return t("providers.connectionCheck.compatibility.reasons.version_upstream_unavailable", values);
    case "version_malformed_response":
      return t("providers.connectionCheck.compatibility.reasons.version_malformed_response", values);
  }
};

interface LlamaSwapCompatibilityNoticeProps {
  compatibility: LlamaSwapCompatibility;
}

// Renders the backend eligibility verdict as-is; the minimum version comes from the response.
export const LlamaSwapCompatibilityNotice = ({ compatibility }: LlamaSwapCompatibilityNoticeProps) => {
  const { t } = useTranslation();
  const { eligibility, reason, actual_version: actualVersion, minimum_supported_version: minimum } = compatibility;
  const values = {
    version: actualVersion ?? t("providers.connectionCheck.compatibility.versionUnknown"),
    minimum,
  };
  const variant = eligibility === "supported" ? "success" : eligibility === "unsupported" ? "error" : "warning";

  return (
    <InlineNotice variant={variant} density="compact">
      <div>{eligibilityText(t, eligibility, values)}</div>
      {reason && <div className="mt-1">{reasonText(t, reason, values)}</div>}
      {eligibility !== "supported" && (
        <div className="mt-1">{t("providers.connectionCheck.compatibility.saveAllowed")}</div>
      )}
    </InlineNotice>
  );
};
