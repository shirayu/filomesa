import { CheckCircle2, CircleHelp, type LucideIcon, TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { PageDetailTableRow } from "@/components/layout/body";
import { LLAMA_SWAP_MINIMUM_SUPPORTED_VERSION } from "@/types/api/contracts.gen";
import type {
  LlamaSwapConfigReadbackResponse,
  LlamaSwapLoadingStateRecommendationStatus,
  LlamaSwapRecommendationNextAction,
  LlamaSwapTimeoutRecommendationStatus,
} from "@/types/api/types.gen";

const LLAMA_SWAP_HEALTH_CHECK_TIMEOUT_DOC_URL = `https://github.com/mostlygeek/llama-swap/blob/${LLAMA_SWAP_MINIMUM_SUPPORTED_VERSION}/docs/config.example.yaml#L19-L25`;
const LLAMA_SWAP_SEND_LOADING_STATE_DOC_URL = `https://github.com/mostlygeek/llama-swap/blob/${LLAMA_SWAP_MINIMUM_SUPPORTED_VERSION}/docs/config.example.yaml#L169-L178`;

const formatTimeout = (seconds: number | null | undefined, unavailableLabel: string): string =>
  seconds === null || seconds === undefined ? unavailableLabel : `${seconds} seconds`;

const ConfigKeyLink = ({ href, label }: { href: string; label: string }): ReactNode => (
  <a
    href={href}
    target="_blank"
    rel="noopener noreferrer"
    className="underline decoration-dotted underline-offset-2 hover:text-primary focus:outline-none focus-visible:ring-2 focus-visible:ring-ring"
  >
    {label}
  </a>
);

const getTimeoutRecommendationStatusLabel = (
  status: LlamaSwapTimeoutRecommendationStatus,
  t: (key: string) => string,
): string => {
  switch (status) {
    case "aligned":
      return t("providers.readback.recommendationStatuses.aligned");
    case "too_short":
      return t("providers.readback.recommendationStatuses.too_short");
    case "unavailable":
      return t("providers.readback.recommendationStatuses.unavailable");
  }
};

const getLoadingStateRecommendationStatusLabel = (
  status: LlamaSwapLoadingStateRecommendationStatus,
  t: (key: string) => string,
): string => {
  switch (status) {
    case "enabled":
      return t("providers.readback.recommendationStatuses.enabled");
    case "disabled":
      return t("providers.readback.recommendationStatuses.disabled");
    case "unavailable":
      return t("providers.readback.recommendationStatuses.unavailable");
  }
};

const getNextActionLabel = (action: LlamaSwapRecommendationNextAction, t: (key: string) => string): ReactNode => {
  switch (action) {
    case "none":
      return t("providers.readback.nextActions.none");
    case "increase_stream_model_load_timeout":
      return (
        <>
          {`${t("providers.readback.nextActions.increase_stream_model_load_timeout")} (`}
          <code>stream_model_load_timeout_seconds</code>
          {", "}
          <ConfigKeyLink
            href={LLAMA_SWAP_HEALTH_CHECK_TIMEOUT_DOC_URL}
            label={t("providers.readback.configKeys.healthCheckTimeout")}
          />
          )
        </>
      );
    case "enable_global_send_loading_state":
      return (
        <>
          {`${t("providers.readback.nextActions.enable_global_send_loading_state")} (`}
          <ConfigKeyLink
            href={LLAMA_SWAP_SEND_LOADING_STATE_DOC_URL}
            label={t("providers.readback.configKeys.sendLoadingState")}
          />
          )
        </>
      );
    case "inspect_provider_configuration":
      return (
        <>
          {`${t("providers.readback.nextActions.inspect_provider_configuration")} (`}
          <code>stream_model_load_timeout_seconds</code>)
        </>
      );
    case "inspect_upstream_snapshot":
      return (
        <>
          {`${t("providers.readback.nextActions.inspect_upstream_snapshot")} (`}
          <ConfigKeyLink
            href={LLAMA_SWAP_HEALTH_CHECK_TIMEOUT_DOC_URL}
            label={t("providers.readback.configKeys.healthCheckTimeout")}
          />{" "}
          /{" "}
          <ConfigKeyLink
            href={LLAMA_SWAP_SEND_LOADING_STATE_DOC_URL}
            label={t("providers.readback.configKeys.sendLoadingState")}
          />
          )
        </>
      );
  }
};

const getRecommendationStatusVisual = (
  status: LlamaSwapTimeoutRecommendationStatus | LlamaSwapLoadingStateRecommendationStatus,
): { icon: LucideIcon; className: string } => {
  switch (status) {
    case "aligned":
    case "enabled":
      return { icon: CheckCircle2, className: "text-success-foreground" };
    case "too_short":
    case "disabled":
      return { icon: TriangleAlert, className: "text-warning-foreground" };
    case "unavailable":
      return { icon: CircleHelp, className: "text-muted-foreground" };
  }
};

interface RecommendationValueCellProps {
  status: LlamaSwapTimeoutRecommendationStatus | LlamaSwapLoadingStateRecommendationStatus;
  statusLabel: string;
  savedOrObservedLabel: string;
  recommendedLabel: string;
  nextAction: LlamaSwapRecommendationNextAction;
  unavailableLabel: string;
  t: (key: string) => string;
}

const RecommendationValueCell = ({
  status,
  statusLabel,
  savedOrObservedLabel,
  recommendedLabel,
  nextAction,
  unavailableLabel,
  t,
}: RecommendationValueCellProps) => {
  const { icon: StatusIcon, className } = getRecommendationStatusVisual(status);

  return (
    <div className="space-y-1">
      <div className="flex items-center gap-2">
        <StatusIcon className={`h-4 w-4 ${className}`} aria-label={statusLabel} role="img" />
        <span>{savedOrObservedLabel}</span>
      </div>
      <div className="text-muted-foreground text-sm">{recommendedLabel}</div>
      {nextAction !== "none" && (
        <div className="text-warning-foreground text-sm">
          {t("providers.readback.nextActionLabel")}: {getNextActionLabel(nextAction, t)}
        </div>
      )}
      {status === "unavailable" && nextAction === "none" && (
        <div className="text-muted-foreground text-sm">{unavailableLabel}</div>
      )}
    </div>
  );
};

interface LlamaSwapReadbackRecommendationRowsProps {
  snapshot: LlamaSwapConfigReadbackResponse;
  unavailableLabel: string;
}

export const LlamaSwapReadbackRecommendationRows = ({
  snapshot,
  unavailableLabel,
}: LlamaSwapReadbackRecommendationRowsProps) => {
  const { t } = useTranslation();

  return (
    <>
      <PageDetailTableRow
        label={t("providers.readback.streamModelLoadTimeout")}
        value={
          <RecommendationValueCell
            status={snapshot.recommendation.timeout.status}
            statusLabel={getTimeoutRecommendationStatusLabel(snapshot.recommendation.timeout.status, t)}
            savedOrObservedLabel={`${t("providers.readback.saved")}: ${formatTimeout(
              snapshot.recommendation.timeout.saved_stream_model_load_timeout_seconds,
              unavailableLabel,
            )}`}
            recommendedLabel={`${t("providers.readback.recommendedMinimum")}: ${formatTimeout(
              snapshot.recommendation.timeout.recommended_stream_model_load_timeout_seconds,
              unavailableLabel,
            )}`}
            nextAction={snapshot.recommendation.timeout.next_action}
            unavailableLabel={unavailableLabel}
            t={t}
          />
        }
      />
      <PageDetailTableRow
        label={t("providers.readback.sendLoadingState")}
        value={
          <RecommendationValueCell
            status={snapshot.recommendation.loading_state.status}
            statusLabel={getLoadingStateRecommendationStatusLabel(snapshot.recommendation.loading_state.status, t)}
            savedOrObservedLabel={`${t("providers.readback.observed")}: ${
              snapshot.recommendation.loading_state.observed_global_send_loading_state === null
                ? unavailableLabel
                : snapshot.recommendation.loading_state.observed_global_send_loading_state
                  ? t("providers.llamaSwapGuide.values.enabled")
                  : t("providers.llamaSwapGuide.values.disabled")
            }`}
            recommendedLabel={`${t("providers.readback.recommended")}: ${
              snapshot.recommendation.loading_state.recommended_global_send_loading_state
                ? t("providers.llamaSwapGuide.values.enabled")
                : t("providers.llamaSwapGuide.values.disabled")
            }`}
            nextAction={snapshot.recommendation.loading_state.next_action}
            unavailableLabel={unavailableLabel}
            t={t}
          />
        }
      />
    </>
  );
};
