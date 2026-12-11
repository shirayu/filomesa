import { ExternalLink, RefreshCw, Star } from "lucide-react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { ModelLabelInlineContent } from "@/components/ModelLabelDisplay";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { getProviderDetailsPath, type ProviderDetailsNavigationState } from "@/constants/provider-details-routes";
import { ROUTES } from "@/constants/routes.gen";
import { SECOND_TICK_INTERVAL_MS } from "@/constants/ui";
import { useProviderStatus } from "@/hooks/api/useProviderStatus";
import type { ModelLabelDefinition } from "@/types/api/types.gen";
import type { ModelLabelId } from "@/types/semantic-types.gen";
import type { ModelDetailInfo } from "@/utils/modelDetailInfo";
import { getModelLabelAccessibleName } from "@/utils/modelLabels";
import { ModelInfoDetails, ProviderInfoDetails } from "./ModelDetailsSection";

export type ModelAnnotationPanelFields = {
  alias: string;
  notes: string;
  labelIds: ModelLabelId[];
  favorite: boolean;
  onAliasChange: (value: string) => void;
  onNotesChange: (value: string) => void;
  onToggleFavorite: () => void;
  onToggleLabel: (labelId: ModelLabelId) => void;
};

export type ModelAnnotationPanelSaveState = {
  statusClassName: string;
  statusLabel: string;
  saveStatus: "idle" | "saving" | "saved" | "error";
  saveError: string | null;
  onRetrySave: () => void;
};

export type ModelAnnotationPanelLabelCatalog = {
  labelDefinitions: ModelLabelDefinition[];
  labelReloadStatus?: "idle" | "reloading" | "error";
  onReloadLabelDefinitions?: () => void;
};

type ModelAnnotationPanelProps = {
  modelId: string;
  modelName: string;
  model?: ModelDetailInfo | null;
  providerInfoQueryEnabled?: boolean;
  fields: ModelAnnotationPanelFields;
  saveState: ModelAnnotationPanelSaveState;
  labelCatalog: ModelAnnotationPanelLabelCatalog;
};

const labelIsSelected = (labelIds: ModelLabelId[], labelId: ModelLabelId): boolean => labelIds.includes(labelId);

export const ModelAnnotationPanel = ({
  modelId,
  modelName,
  model,
  providerInfoQueryEnabled = true,
  fields,
  saveState,
  labelCatalog,
}: ModelAnnotationPanelProps) => {
  const { alias, notes, labelIds, favorite, onAliasChange, onNotesChange, onToggleFavorite, onToggleLabel } = fields;
  const { statusClassName, statusLabel, saveStatus, saveError, onRetrySave } = saveState;
  const { labelDefinitions, labelReloadStatus, onReloadLabelDefinitions } = labelCatalog;
  const { t } = useTranslation();
  const providerStatus = useProviderStatus(model?.providerId, {
    enabled: providerInfoQueryEnabled && Boolean(model?.providerId),
    refetchIntervalMs: false,
  });
  const nowMs = useNowMs();

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-[auto_minmax(0,1fr)] items-start gap-x-3 gap-y-4">
        <Label className="pt-0.5 text-sm">{t("models.details.modelInfo")}</Label>
        <ModelInfoDetails modelId={modelId} modelName={modelName} model={model} t={t} />

        <div className="flex flex-col pt-0.5">
          <Label className="text-sm">{t("models.details.providerInfo")}</Label>
          {model?.providerId && (
            <div className="-ml-2 mt-1 flex items-center gap-1">
              <Button asChild type="button" variant="ghost" size="icon-sm">
                <Link
                  to={getProviderDetailsPath(model.providerId)}
                  state={{ backRoute: ROUTES.MODELS_ROOT } satisfies ProviderDetailsNavigationState}
                  target="_blank"
                  rel="noopener noreferrer"
                  aria-label={t("models.details.providerResourcesDetails")}
                  title={t("models.details.providerResourcesDetails")}
                >
                  <ExternalLink className="h-3.5 w-3.5" />
                </Link>
              </Button>
              <Button
                type="button"
                variant="ghost"
                size="icon-sm"
                aria-label={t("models.details.refreshProviderInfo")}
                title={t("models.details.refreshProviderInfo")}
                disabled={providerStatus.isFetching}
                onClick={() => void providerStatus.refetch()}
              >
                <RefreshCw className={`h-3.5 w-3.5 ${providerStatus.isFetching ? "animate-spin" : ""}`} />
              </Button>
            </div>
          )}
        </div>
        <ProviderInfoDetails model={model} t={t} providerStatus={providerStatus} nowMs={nowMs} />

        <Label htmlFor="model-annotation-alias" className="pt-2 text-sm">
          {t("models.annotation.alias")}
        </Label>
        <Input
          id="model-annotation-alias"
          className="h-9"
          value={alias}
          onChange={(event) => onAliasChange(event.target.value)}
          placeholder={t("models.annotation.aliasPlaceholder")}
          maxLength={120}
        />

        <div className="flex flex-col pt-1">
          <Label>{t("models.annotation.labels")}</Label>
          <div className="-ml-2 mt-1 flex items-center gap-1">
            <Button asChild type="button" variant="ghost" size="icon-sm">
              <Link
                to={ROUTES.MODELS_LABELS}
                target="_blank"
                rel="noopener noreferrer"
                aria-label={t("models.annotation.manageLabels")}
                title={t("models.annotation.manageLabels")}
              >
                <ExternalLink className="h-3.5 w-3.5" />
              </Link>
            </Button>
            {onReloadLabelDefinitions ? (
              <Button
                type="button"
                variant="ghost"
                size="icon-sm"
                aria-label={t("models.annotation.reloadLabels")}
                title={t("models.annotation.reloadLabels")}
                disabled={labelReloadStatus === "reloading"}
                onClick={onReloadLabelDefinitions}
              >
                <RefreshCw className={`h-3.5 w-3.5 ${labelReloadStatus === "reloading" ? "animate-spin" : ""}`} />
              </Button>
            ) : null}
          </div>
        </div>
        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              variant={favorite ? "secondary" : "outline"}
              size="sm"
              className={
                favorite
                  ? "h-8 gap-1.5 border border-amber-300 bg-amber-50 text-amber-700 hover:bg-amber-100"
                  : "h-8 gap-1.5"
              }
              aria-pressed={favorite}
              aria-label={t("models.annotation.favorite")}
              onClick={onToggleFavorite}
            >
              <Star className={`h-4 w-4 ${favorite ? "fill-current" : "text-muted-foreground"}`} />
            </Button>
            {labelDefinitions.length === 0 ? (
              <span className="inline-flex h-8 items-center text-sm text-muted-foreground">
                {t("models.annotation.noLabels")}
              </span>
            ) : (
              labelDefinitions.map((label) => {
                const selected = labelIsSelected(labelIds, label.label_id);
                return (
                  <Button
                    key={label.label_id}
                    type="button"
                    variant={selected ? "default" : "outline"}
                    size="sm"
                    className="h-8 gap-1.5"
                    aria-pressed={selected}
                    aria-label={getModelLabelAccessibleName(label)}
                    title={getModelLabelAccessibleName(label)}
                    onClick={() => onToggleLabel(label.label_id)}
                  >
                    <ModelLabelInlineContent label={label} />
                  </Button>
                );
              })
            )}
          </div>
          {labelReloadStatus === "error" ? (
            <p className="text-xs text-destructive">{t("models.annotation.reloadLabelsFailed")}</p>
          ) : null}
        </div>

        <Label htmlFor="model-annotation-notes" className="pt-2">
          {t("models.annotation.notes")}
        </Label>
        <Textarea
          id="model-annotation-notes"
          placeholder={t("models.annotation.notesPlaceholder")}
          value={notes}
          onChange={(event) => onNotesChange(event.target.value)}
          rows={4}
        />
      </div>

      <div className="flex flex-col items-end gap-1">
        <span className="text-sm text-muted-foreground">{t("models.annotation.autoSaveHint")}</span>
        {statusLabel && <span className={`text-sm ${statusClassName}`}>{statusLabel}</span>}
        {saveStatus === "error" && saveError ? (
          <div className="flex w-full flex-wrap items-center justify-end gap-2">
            <span className="text-xs text-destructive">{saveError}</span>
            <Button type="button" variant="ghost" size="sm" onClick={onRetrySave}>
              {t("models.annotation.retry")}
            </Button>
          </div>
        ) : null}
      </div>
    </div>
  );
};

const useNowMs = (): number => {
  const [nowMs, setNowMs] = useState(() => Date.now());

  useEffect(() => {
    const intervalHandle = window.setInterval(() => setNowMs(Date.now()), SECOND_TICK_INTERVAL_MS);
    return () => window.clearInterval(intervalHandle);
  }, []);

  return nowMs;
};
