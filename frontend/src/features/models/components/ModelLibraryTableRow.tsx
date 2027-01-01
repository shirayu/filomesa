import { Pencil, Star } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { ModelCapabilityDisplay } from "@/components/ModelCapabilityDisplay";
import { ModelLabelBadge } from "@/components/ModelLabelDisplay";
import { buttonVariants } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { SurfaceIconButton } from "@/components/ui/surface-icon-button";
import { SelectableTableRow, TableCell } from "@/components/ui/table";
import { getProviderDetailsPath, type ProviderDetailsNavigationState } from "@/constants/provider-details-routes";
import { ROUTES } from "@/constants/routes.gen";
import { cn } from "@/lib/utils";
import { formatBytes } from "@/utils/formatBytes";
import type { ModelLabelDefinition, ModelLabelGroupDefinition, ModelSettingUpdate } from "@/types/api/types.gen";
import type { ModelAnnotationKey, ModelLabelGroupId } from "@/types/semantic-types.gen";
import { modelDetailInfoFromCatalogItem } from "@/utils/modelDetailInfo";
import type { ModelCatalogViewItem } from "../hooks/useModelCatalog";
import { ModelAnnotationPopover } from "./ModelAnnotationDialog";

export type ModelLibraryTableRowAnnotation = {
  annotationOpen: boolean;
  onAnnotationOpenChange: (key: ModelAnnotationKey, open: boolean) => void;
  onSaveAnnotation: (key: ModelAnnotationKey, preference: ModelSettingUpdate) => Promise<void> | void;
};

type ModelLibraryTableRowProps = {
  item: ModelCatalogViewItem;
  labelDefinitions: ModelLabelDefinition[];
  labelGroupsById: Map<ModelLabelGroupId, ModelLabelGroupDefinition>;
  isBulkSelectionMode: boolean;
  isSelected: boolean;
  onToggleSelected: (key: ModelAnnotationKey, checked: boolean) => void;
  annotation: ModelLibraryTableRowAnnotation;
};

export const ModelLibraryTableRow = ({
  item,
  isBulkSelectionMode,
  isSelected,
  labelDefinitions,
  labelGroupsById,
  onToggleSelected,
  annotation,
}: ModelLibraryTableRowProps) => {
  const { annotationOpen, onAnnotationOpenChange, onSaveAnnotation } = annotation;
  const { t } = useTranslation();
  const providerAppearancesByName = new Map(
    item.providerAppearances.map((appearance) => [appearance.provider_name ?? appearance.provider_id, appearance]),
  );

  return (
    <SelectableTableRow
      key={item.canonicalModelKey}
      data-testid="virtua-model-library-row"
      data-model-key={item.canonicalModelKey}
      selectable={isBulkSelectionMode}
      selected={isSelected}
      onSelect={() => onToggleSelected(item.canonicalModelKey, !isSelected)}
    >
      {isBulkSelectionMode ? (
        <TableCell>
          <Checkbox
            checked={isSelected}
            onCheckedChange={(checked) => onToggleSelected(item.canonicalModelKey, checked === true)}
            aria-label={t("models.library.table.selectModel", { name: item.displayName })}
          />
        </TableCell>
      ) : null}
      <TableCell className="min-w-[220px]">
        <div className="space-y-1">
          <div className="flex min-w-0 flex-wrap items-center gap-2">
            <span className="font-medium">{item.annotation?.alias || item.displayName}</span>
            {item.annotation?.favorite ? <Star className="h-4 w-4 fill-current text-amber-500" /> : null}
          </div>
          <p className="break-all font-mono text-xs text-muted-foreground">{item.canonicalModelKey}</p>
        </div>
      </TableCell>
      <TableCell className="min-w-0">
        <div className="flex max-w-[220px] flex-wrap gap-1">
          {item.labels.map((label) => (
            <ModelLabelBadge
              key={label.label_id}
              label={label}
              group={label.group_id ? labelGroupsById.get(label.group_id) : undefined}
            />
          ))}
        </div>
      </TableCell>
      <ProviderCell
        providerNames={item.providerNames}
        providerAppearancesByName={providerAppearancesByName}
        orphanLabel={t("models.library.table.orphanProvider")}
        detailsTitle={t("models.details.providerResourcesDetails")}
      />
      <TableCell className="whitespace-nowrap text-xs">
        <div className="space-y-1">
          <p>
            {t("models.library.table.vram")}: {item.source.estimated_vram_bytes == null
              ? t("models.details.unknown")
              : formatBytes(item.source.estimated_vram_bytes)}
          </p>
          <p className="text-muted-foreground">
            {t("models.library.table.fileSize")}: {item.source.file_size_bytes == null
              ? t("models.details.unknown")
              : formatBytes(item.source.file_size_bytes)}
          </p>
        </div>
      </TableCell>
      <TableCell className="whitespace-nowrap font-mono text-xs">
        {item.source.context_window_tokens == null
          ? t("models.details.unknown")
          : `${item.source.context_window_tokens.toLocaleString()} ${t("models.details.tokenUnit")}`}
      </TableCell>
      <TableCell>
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-1" aria-label={t("chat.models.capability.direction.in")}>
            <ModelCapabilityDisplay
              capability="image_input"
              support={item.source.capabilities?.image_input ?? "unknown"}
              t={t}
            />
            <ModelCapabilityDisplay
              capability="audio_input"
              support={item.source.capabilities?.audio_input ?? "unknown"}
              t={t}
            />
          </div>
          <div className="flex items-center gap-1" aria-label={t("chat.models.capability.direction.out")}>
            <ModelCapabilityDisplay
              capability="image_output"
              support={item.source.capabilities?.image_output ?? "unknown"}
              t={t}
            />
            <ModelCapabilityDisplay
              capability="audio_output"
              support={item.source.capabilities?.audio_output ?? "unknown"}
              t={t}
            />
          </div>
        </div>
      </TableCell>
      <TableCell className="whitespace-nowrap">{item.source.model_family || t("models.details.unknown")}</TableCell>
      <TableCell className="min-w-[260px] break-words">
        <div className="space-y-1 text-sm">
          {item.annotation?.notes ? (
            <p className="line-clamp-2 whitespace-pre-wrap text-muted-foreground">{item.annotation.notes}</p>
          ) : null}
        </div>
      </TableCell>
      <TableCell className="whitespace-nowrap text-right">
        <ModelAnnotationPopover
          open={annotationOpen}
          onOpenChange={(open) => onAnnotationOpenChange(item.canonicalModelKey, open)}
          subject={{
            modelId: item.displayName,
            modelName: item.displayName,
            currentPreference: item.annotation ?? null,
            preferenceKey: item.canonicalModelKey,
            labelDefinitions,
            model: modelDetailInfoFromCatalogItem(item.source),
          }}
          persistence={{
            onSave: (preference, preferenceKey) =>
              onSaveAnnotation(preferenceKey ?? item.canonicalModelKey, preference),
          }}
        >
          <SurfaceIconButton
            type="button"
            size="icon"
            aria-label={t("common.actions.edit")}
            title={t("common.actions.edit")}
          >
            <Pencil className="h-4 w-4" />
          </SurfaceIconButton>
        </ModelAnnotationPopover>
      </TableCell>
    </SelectableTableRow>
  );
};

type ProviderCellProps = {
  providerNames: string[];
  providerAppearancesByName: Map<string, ModelCatalogViewItem["providerAppearances"][number]>;
  orphanLabel: string;
  detailsTitle: string;
};

const providerButtonClass = buttonVariants({ variant: "outline", size: "sm", className: "h-7 px-2 text-xs" });

const ProviderCell = ({ providerNames, providerAppearancesByName, orphanLabel, detailsTitle }: ProviderCellProps) => (
  <TableCell>
    <div className="flex max-w-[180px] flex-wrap gap-1">
      {providerNames.length === 0 ? (
        <Link
          to={ROUTES.MODELS_ANNOTATIONS_ORPHANS}
          className={buttonVariants({ variant: "destructive", size: "sm", className: "h-7 px-2 text-xs" })}
        >
          {orphanLabel}
        </Link>
      ) : (
        providerNames.map((providerName) => {
          const providerId = providerAppearancesByName.get(providerName)?.provider_id;
          return providerId ? (
            <Link
              key={providerName}
              to={getProviderDetailsPath(providerId)}
              state={{ backRoute: ROUTES.MODELS_ROOT } satisfies ProviderDetailsNavigationState}
              className={providerButtonClass}
              title={detailsTitle}
            >
              {providerName}
            </Link>
          ) : (
            <span key={providerName} className={cn(providerButtonClass, "opacity-70")}>
              {providerName}
            </span>
          );
        })
      )}
    </div>
  </TableCell>
);
