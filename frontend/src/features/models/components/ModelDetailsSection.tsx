import type { UseQueryResult } from "@tanstack/react-query";
import { ExternalLink } from "lucide-react";
import type { ReactNode } from "react";
import { SECTION_HEADING } from "@/components/layout/layout-tokens";
import { ModelCapabilityDisplay } from "@/components/ModelCapabilityDisplay";
import { ProviderRuntimeStatusSummary } from "@/components/ProviderRuntimeStatusSummary";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { LLAMA_SWAP_CONFIG_DOC_URL } from "@/constants/provider-docs";
import { useProviderStatus } from "@/hooks/api/useProviderStatus";
import type { ProviderType } from "@/types/api/contracts.gen";
import type { ContextWindowSource, InputLimitSource, ProviderRuntimeStatusResponse } from "@/types/api/types.gen";
import type { ProviderId, TokenCount } from "@/types/semantic-types.gen";
import type { TranslationFunction } from "@/types/translation";
import { formatBytes } from "@/utils/formatBytes";
import type { ModelDetailInfo } from "@/utils/modelDetailInfo";
import { LLAMA_SWAP_PROVIDER_TYPE } from "@/utils/providerPresets";
import { DecisionOutputNotice } from "./DecisionOutputNotice";
import { EmbeddingsNotice } from "./EmbeddingsNotice";

interface DetailItemProps {
  label: string;
  value: ReactNode;
  title?: string;
  mono?: boolean;
}

const DetailItem = ({ label, value, title, mono = false }: DetailItemProps) => (
  <>
    <span className="shrink-0 text-xs text-muted-foreground">{label}</span>
    <div
      className={`min-w-0 max-w-full break-all rounded bg-muted px-1.5 py-0.5 text-xs text-foreground ${mono ? "font-mono" : ""}`}
      title={title ?? (typeof value === "string" ? value : undefined)}
    >
      {value}
    </div>
  </>
);
interface UnknownModelMetadataValueProps {
  t: TranslationFunction;
  providerType?: ProviderType;
}

const UnknownModelMetadataValue = ({ t, providerType }: UnknownModelMetadataValueProps) => {
  if (providerType !== LLAMA_SWAP_PROVIDER_TYPE) return <>{t("models.details.unknown")}</>;

  return (
    <Popover>
      <PopoverTrigger asChild>
        <button
          type="button"
          className="rounded-sm underline decoration-dotted underline-offset-2 hover:text-primary focus:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          aria-label={t("models.details.metadataHelp.trigger")}
          title={t("models.details.metadataHelp.trigger")}
        >
          {t("models.details.unknown")}
        </button>
      </PopoverTrigger>
      <PopoverContent className="w-[min(24rem,calc(100vw-2rem))] p-3" align="start">
        <div className="space-y-2 text-sm">
          <p className="font-medium">{t("models.details.metadataHelp.title")}</p>
          <p className="text-muted-foreground">{t("models.details.metadataHelp.description")}</p>
          <pre className="overflow-x-auto rounded bg-muted p-2 text-xs">
            <code>{t("models.details.metadataHelp.configExample")}</code>
          </pre>
          <a
            href={LLAMA_SWAP_CONFIG_DOC_URL}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 underline"
          >
            {t("models.details.metadataHelp.documentation")}
            <ExternalLink className="h-3.5 w-3.5" />
          </a>
        </div>
      </PopoverContent>
    </Popover>
  );
};

interface ModelDetailsSectionProps {
  modelId: string;
  modelName: string;
  model: ModelDetailInfo | null | undefined;
  t: TranslationFunction;
}

const DetailGrid = ({ children }: { children: ReactNode }) => (
  <div className="grid grid-cols-[auto_minmax(0,1fr)] items-start gap-x-1.5 gap-y-1">{children}</div>
);

const formatTokenCount = (value: TokenCount | null | undefined, unknownLabel: string, tokenUnit: string): string =>
  value == null ? unknownLabel : `${value.toLocaleString()} ${tokenUnit}`;

const getContextWindowSourceLabel = (source: ContextWindowSource, t: (key: string) => string): string => {
  switch (source) {
    case "configured":
      return t("models.details.sources.configured");
    case "provider_reported":
      return t("models.details.sources.providerReported");
  }
};

const getInputLimitSourceLabel = (source: InputLimitSource, t: (key: string) => string): string => {
  switch (source) {
    case "litellm_catalog":
      return t("models.details.sources.litellmCatalog");
  }
};

interface ProviderRuntimeStatusDetailItemProps {
  providerId?: ProviderId;
  t: TranslationFunction;
  providerStatus?: UseQueryResult<ProviderRuntimeStatusResponse | undefined, unknown>;
  nowMs?: number;
}

const ProviderRuntimeStatusDetailItem = ({
  providerId,
  t,
  providerStatus,
  nowMs,
}: ProviderRuntimeStatusDetailItemProps) => {
  const fallbackProviderStatus = useProviderStatus(providerId, {
    enabled: true,
    refetchIntervalMs: false,
  });
  const currentProviderStatus = providerStatus ?? fallbackProviderStatus;

  return (
    <DetailItem
      label={t("models.details.resources")}
      value={
        providerId ? (
          <span className="flex min-w-0 items-center gap-1.5">
            <span className="min-w-0 flex-1">
              <ProviderRuntimeStatusSummary status={currentProviderStatus} t={t} showSampleTime nowMs={nowMs} />
            </span>
          </span>
        ) : (
          t("models.details.unknown")
        )
      }
    />
  );
};

export const ModelInfoDetails = ({ modelId, modelName, model, t }: ModelDetailsSectionProps) => (
  <DetailGrid>
    <DetailItem label={t("models.details.name")} value={modelName || modelId || t("models.details.unknown")} />
    <DetailItem label={t("models.details.modelId")} value={modelId || t("models.details.unknown")} mono />
    <DetailItem
      label={t("models.details.family")}
      value={
        model?.modelFamily || (
          <UnknownModelMetadataValue
            t={t}
            providerType={model?.providerTypes.find((type) => type === LLAMA_SWAP_PROVIDER_TYPE)}
          />
        )
      }
    />
    <DetailItem
      label={t("models.details.size")}
      value={
        model?.estimatedVramBytes != null ? (
          formatBytes(model.estimatedVramBytes)
        ) : (
          <UnknownModelMetadataValue
            t={t}
            providerType={model?.providerTypes.find((type) => type === LLAMA_SWAP_PROVIDER_TYPE)}
          />
        )
      }
    />
    <DetailItem
      label={t("models.details.fileSize")}
      value={
        model?.fileSizeBytes != null ? (
          formatBytes(model.fileSizeBytes)
        ) : (
          <UnknownModelMetadataValue
            t={t}
            providerType={model?.providerTypes.find((type) => type === LLAMA_SWAP_PROVIDER_TYPE)}
          />
        )
      }
    />
    <DetailItem
      label={t("models.details.contextWindow")}
      value={formatTokenCount(model?.contextWindowTokens, t("models.details.unknown"), t("models.details.tokenUnit"))}
      mono
    />
    <DetailItem
      label={t("models.details.contextWindowSource")}
      value={
        model?.contextWindowSource
          ? getContextWindowSourceLabel(model.contextWindowSource, t)
          : t("models.details.notProvided")
      }
    />
    <DetailItem
      label={t("models.details.inputLimit")}
      value={
        model?.contextWindowTokens != null && model.inputLimitTokens == null
          ? t("models.details.notProvided")
          : formatTokenCount(model?.inputLimitTokens, t("models.details.unknown"), t("models.details.tokenUnit"))
      }
      mono
    />
    <DetailItem
      label={t("models.details.inputLimitSource")}
      value={
        model?.inputLimitSource ? getInputLimitSourceLabel(model.inputLimitSource, t) : t("models.details.notProvided")
      }
    />
    <DetailItem
      label={t("models.details.capabilities")}
      value={
        <div className="flex flex-wrap items-start gap-2">
          <ModelCapabilityDisplay
            capability="image_input"
            support={model?.capabilities?.image_input}
            showSupportedMark
            t={t}
          />
          <ModelCapabilityDisplay
            capability="image_output"
            support={model?.capabilities?.image_output}
            showSupportedMark
            t={t}
          />
          <ModelCapabilityDisplay
            capability="audio_input"
            support={model?.capabilities?.audio_input}
            showSupportedMark
            t={t}
          />
          <ModelCapabilityDisplay
            capability="audio_output"
            support={model?.capabilities?.audio_output}
            showSupportedMark
            t={t}
          />
          <ModelCapabilityDisplay
            capability="reasoning"
            support={model?.capabilities?.reasoning ?? "unknown"}
            t={t}
            showSupportedMark
          />
          {model?.capabilities?.decision_output === "supported" ? <DecisionOutputNotice t={t} /> : null}
          {model?.capabilities?.embeddings === "supported" ? <EmbeddingsNotice t={t} /> : null}
        </div>
      }
    />
  </DetailGrid>
);

interface ProviderInfoDetailsProps {
  model: ModelDetailInfo | null | undefined;
  t: TranslationFunction;
  providerStatus?: UseQueryResult<ProviderRuntimeStatusResponse | undefined, unknown>;
  nowMs?: number;
}

export const ProviderInfoDetails = ({ model, t, providerStatus, nowMs }: ProviderInfoDetailsProps) => (
  <DetailGrid>
    <DetailItem
      label={t("models.details.provider")}
      value={model?.providerNames?.length ? model.providerNames.join(", ") : t("models.details.unknown")}
    />
    <DetailItem
      label={t("models.details.providerType")}
      value={model?.providerTypes?.length ? model.providerTypes.join(", ") : t("models.details.unknown")}
      mono
    />
    <ProviderRuntimeStatusDetailItem
      providerId={model?.providerId}
      t={t}
      providerStatus={providerStatus}
      nowMs={nowMs}
    />
  </DetailGrid>
);

export const ModelDetailsSection = ({ modelId, modelName, model, t }: ModelDetailsSectionProps) => {
  return (
    <div className="flex min-w-0 flex-col gap-3">
      <section className="flex min-w-0 flex-col gap-1.5">
        <h4 className={SECTION_HEADING.h4.text}>{t("models.details.modelInfo")}</h4>
        <ModelInfoDetails modelId={modelId} modelName={modelName} model={model} t={t} />
      </section>

      <section className="flex min-w-0 flex-col gap-1.5">
        <h4 className={SECTION_HEADING.h4.text}>{t("models.details.providerInfo")}</h4>
        <ProviderInfoDetails model={model} t={t} />
      </section>
    </div>
  );
};
