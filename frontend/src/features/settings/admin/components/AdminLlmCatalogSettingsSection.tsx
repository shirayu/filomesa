import { useState } from "react";
import { useTranslation } from "react-i18next";
import {
  DefaultValueHint,
  SettingsFormRow,
  SettingsGroup,
  settingsDefaultNone,
  settingsDefaultShown,
} from "@/components/layout/body";
import { SURFACE_LAYOUT } from "@/components/layout/layout-tokens";
import { RelativeTimestamp } from "@/components/RelativeTimestamp";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { VisualCategory } from "@/constants/visual-categories";
import { LLM_CATALOG_DEFAULT } from "@/features/settings/admin/utils/settingDefaults";
import { useLlmCatalogStatus, useRefreshLlmCatalog } from "@/hooks/resources/useSettings";

export type LlmCatalogFormData = {
  fetch_url: string;
  ttl_seconds: number;
};

export type LlmCatalogFieldErrors = Partial<Record<keyof LlmCatalogFormData, string>>;

export function AdminLlmCatalogSettingsSection({
  draft,
  dirty,
  errors,
  onChange,
  category,
}: {
  draft: LlmCatalogFormData;
  dirty: boolean;
  errors: LlmCatalogFieldErrors;
  onChange: (update: (current: LlmCatalogFormData) => LlmCatalogFormData) => void;
  category: VisualCategory;
}) {
  const { t } = useTranslation();
  const refreshCatalogMutation = useRefreshLlmCatalog();
  const { data: catalogStatus } = useLlmCatalogStatus();
  const [refreshMessage, setRefreshMessage] = useState<string | null>(null);

  return (
    <SettingsGroup title={t("settings.groups.llmCatalogSectionTitle")} category={category}>
      <SettingsFormRow
        dirty={dirty}
        label={<Label htmlFor="fetch_url">{t("settings.fields.llmCatalogFetchUrl")}</Label>}
        control={
          <Input
            id="fetch_url"
            type="url"
            value={draft.fetch_url}
            onChange={(event) => onChange((current) => ({ ...current, fetch_url: event.target.value }))}
            placeholder={t("settings.edit.llmCatalog.fetchUrlPlaceholder")}
            className={SURFACE_LAYOUT.settingsField.control}
          />
        }
        defaultHint={settingsDefaultShown(
          <DefaultValueHint
            defaultValue={LLM_CATALOG_DEFAULT.fetch_url}
            currentValue={draft.fetch_url}
            onReset={() => onChange((current) => ({ ...current, fetch_url: LLM_CATALOG_DEFAULT.fetch_url }))}
          />,
        )}
        feedback={{ error: errors.fetch_url }}
      />
      <SettingsFormRow
        dirty={dirty}
        label={<Label htmlFor="ttl_seconds">{t("settings.fields.llmCatalogTtlSeconds")}</Label>}
        control={
          <Input
            id="ttl_seconds"
            type="number"
            min={0}
            step={1}
            value={Number.isNaN(draft.ttl_seconds) ? "" : draft.ttl_seconds}
            onChange={(event) =>
              onChange((current) => ({
                ...current,
                ttl_seconds: event.target.value === "" ? Number.NaN : event.target.valueAsNumber,
              }))
            }
            className={SURFACE_LAYOUT.settingsField.numericControl}
          />
        }
        defaultHint={settingsDefaultShown(
          <DefaultValueHint
            defaultValue={LLM_CATALOG_DEFAULT.ttl_seconds}
            currentValue={draft.ttl_seconds}
            onReset={() => onChange((current) => ({ ...current, ttl_seconds: LLM_CATALOG_DEFAULT.ttl_seconds }))}
          />,
        )}
        feedback={{ error: errors.ttl_seconds }}
      />
      <SettingsFormRow
        defaultHint={settingsDefaultNone("action")}
        dirty={false}
        label={<Label htmlFor="llm_catalog_refresh">{t("settings.fields.llmCatalogRefresh")}</Label>}
        control={
          <div className="flex flex-wrap items-center gap-3">
            <Button
              id="llm_catalog_refresh"
              type="button"
              variant="outline"
              disabled={refreshCatalogMutation.isPending}
              onClick={() => {
                setRefreshMessage(null);
                refreshCatalogMutation.mutate(undefined, {
                  onSuccess: (result) =>
                    setRefreshMessage(
                      result.refreshed
                        ? t("settings.messages.llmCatalogRefreshResult", { count: result.model_count })
                        : t("settings.messages.llmCatalogRefreshUnavailable"),
                    ),
                });
              }}
            >
              {refreshCatalogMutation.isPending
                ? t("settings.actions.llmCatalogRefreshing")
                : t("settings.actions.llmCatalogRefresh")}
            </Button>
            {refreshMessage ? (
              <span role="status" className="text-sm text-muted-foreground">
                {refreshMessage}
              </span>
            ) : null}
          </div>
        }
      />
      <SettingsFormRow
        defaultHint={settingsDefaultNone("derived")}
        dirty={false}
        label={<Label>{t("settings.fields.llmCatalogStatus")}</Label>}
        control={
          <span role="status" className="text-sm text-muted-foreground">
            <RelativeTimestamp
              value={catalogStatus?.fetched_at}
              emptyLabel={t("settings.messages.llmCatalogStatusNeverFetched")}
            />
            {catalogStatus?.fetched_at
              ? ` - ${t("settings.messages.llmCatalogStatusModelCount", { count: catalogStatus.model_count })}`
              : null}
          </span>
        }
      />
    </SettingsGroup>
  );
}
