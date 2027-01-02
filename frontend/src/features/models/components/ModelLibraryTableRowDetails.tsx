import { useTranslation } from "react-i18next";
import { ModelCapabilityDisplay } from "@/components/ModelCapabilityDisplay";
import { ModelLabelBadge } from "@/components/ModelLabelDisplay";
import type { ModelLabelGroupDefinition } from "@/types/api/types.gen";
import type { ModelLabelGroupId } from "@/types/semantic-types.gen";
import { formatBytes } from "@/utils/formatBytes";
import type { ModelCatalogViewItem } from "../hooks/useModelCatalog";

export const ModelLibraryTableRowDetails = ({
  item,
  labelGroupsById,
}: {
  item: ModelCatalogViewItem;
  labelGroupsById: Map<ModelLabelGroupId, ModelLabelGroupDefinition>;
}) => {
  const { t } = useTranslation();

  return (
    <dl className="grid grid-cols-1 gap-x-4 gap-y-3 text-sm sm:grid-cols-2">
      <Detail label={t("models.library.table.labels")}>
        {item.labels.length > 0 ? (
          <div className="flex flex-wrap gap-1">
            {item.labels.map((label) => (
              <ModelLabelBadge
                key={label.label_id}
                label={label}
                group={label.group_id ? labelGroupsById.get(label.group_id) : undefined}
              />
            ))}
          </div>
        ) : (
          t("models.details.unknown")
        )}
      </Detail>
      <Detail label={t("models.library.table.providers")}>
        {item.providerNames.length > 0 ? item.providerNames.join(", ") : t("models.library.table.orphanProvider")}
      </Detail>
      <Detail label={t("models.library.table.size")}>
        <span>
          {t("models.library.table.vram")}:{" "}
          {item.source.estimated_vram_bytes == null
            ? t("models.details.unknown")
            : formatBytes(item.source.estimated_vram_bytes)}
        </span>
        <span className="block">
          {t("models.library.table.fileSize")}:{" "}
          {item.source.file_size_bytes == null ? t("models.details.unknown") : formatBytes(item.source.file_size_bytes)}
        </span>
      </Detail>
      <Detail label={t("models.library.table.contextWindow")}>
        {item.source.context_window_tokens == null
          ? t("models.details.unknown")
          : `${item.source.context_window_tokens.toLocaleString()} ${t("models.details.tokenUnit")}`}
      </Detail>
      <Detail label={t("models.library.table.capabilities")}>
        <div className="flex flex-wrap items-center gap-2">
          <ModelCapabilityDisplay
            capability="image_input"
            support={item.source.capabilities?.image_input ?? "unknown"}
            t={t}
            variant="detail"
          />
          <ModelCapabilityDisplay
            capability="audio_input"
            support={item.source.capabilities?.audio_input ?? "unknown"}
            t={t}
            variant="detail"
          />
          <ModelCapabilityDisplay
            capability="image_output"
            support={item.source.capabilities?.image_output ?? "unknown"}
            t={t}
            variant="detail"
          />
          <ModelCapabilityDisplay
            capability="audio_output"
            support={item.source.capabilities?.audio_output ?? "unknown"}
            t={t}
            variant="detail"
          />
        </div>
      </Detail>
      <Detail label={t("models.library.table.family")}>
        {item.source.model_family || t("models.details.unknown")}
      </Detail>
      <Detail label={t("models.library.table.annotation")}>
        {item.annotation?.notes || t("models.details.unknown")}
      </Detail>
    </dl>
  );
};

const Detail = ({ label, children }: { label: string; children: React.ReactNode }) => (
  <div className="min-w-0">
    <dt className="font-medium text-muted-foreground">{label}</dt>
    <dd className="mt-0.5 break-words">{children}</dd>
  </div>
);
