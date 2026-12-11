import { useTranslation } from "react-i18next";
import { PageDetailTable, PageDetailTableRow } from "@/components/layout/body";
import type { LlamaSwapConfigReadbackResponse, LlamaSwapReadbackUnavailableReason } from "@/types/api/types.gen";
import { LlamaSwapReadbackRecommendationRows } from "./LlamaSwapReadbackRecommendationRows";

const formatTimeout = (seconds: number | null | undefined, unavailableLabel: string): string =>
  seconds === null || seconds === undefined ? unavailableLabel : `${seconds} seconds`;

const getReasonLabel = (reason: LlamaSwapReadbackUnavailableReason, t: (key: string) => string): string => {
  switch (reason) {
    case "unsupported_version":
      return t("providers.readback.reasons.unsupported_version");
    case "mcp_not_found":
      return t("providers.readback.reasons.mcp_not_found");
    case "auth_unauthorized":
      return t("providers.readback.reasons.auth_unauthorized");
    case "auth_forbidden":
      return t("providers.readback.reasons.auth_forbidden");
    case "timeout":
      return t("providers.readback.reasons.timeout");
    case "malformed_result":
      return t("providers.readback.reasons.malformed_result");
    case "schema_unknown":
      return t("providers.readback.reasons.schema_unknown");
    case "upstream_unavailable":
      return t("providers.readback.reasons.upstream_unavailable");
  }
};

interface LlamaSwapReadbackSnapshotProps {
  snapshot: LlamaSwapConfigReadbackResponse;
  unavailableLabel: string;
}

export const LlamaSwapReadbackSnapshot = ({ snapshot, unavailableLabel }: LlamaSwapReadbackSnapshotProps) => {
  const { t } = useTranslation();
  const modelOverrides = Object.entries(snapshot.models ?? {}).filter(([, value]) => value.state === "explicit");

  return (
    <>
      <PageDetailTable label={t("providers.readback.title")}>
        <PageDetailTableRow label={t("providers.readback.version")} value={snapshot.version ?? unavailableLabel} />
        <PageDetailTableRow
          label={t("providers.readback.status")}
          value={snapshot.status === "available" ? t("providers.readback.available") : unavailableLabel}
        />
        <PageDetailTableRow
          label={t("providers.readback.reason")}
          value={snapshot.reason ? getReasonLabel(snapshot.reason, t) : "-"}
        />
        <PageDetailTableRow
          label={t("providers.readback.healthCheckTimeout")}
          value={formatTimeout(snapshot.health_check_timeout.seconds, unavailableLabel)}
        />
        <PageDetailTableRow
          label={t("providers.readback.modelOverrides")}
          value={t("providers.readback.modelOverrideCount", { count: modelOverrides.length })}
        />
        <LlamaSwapReadbackRecommendationRows snapshot={snapshot} unavailableLabel={unavailableLabel} />
      </PageDetailTable>

      {modelOverrides.length > 0 && (
        <PageDetailTable label={t("providers.readback.modelOverrides")}>
          {modelOverrides.map(([modelId, state]) => (
            <PageDetailTableRow
              key={modelId}
              label={modelId}
              value={
                state.value
                  ? t("providers.llamaSwapGuide.values.enabled")
                  : t("providers.llamaSwapGuide.values.disabled")
              }
            />
          ))}
        </PageDetailTable>
      )}
    </>
  );
};
