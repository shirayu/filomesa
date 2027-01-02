import { Pencil, Star } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Checkbox } from "@/components/ui/checkbox";
import { SurfaceIconButton } from "@/components/ui/surface-icon-button";
import type { ModelLabelDefinition, ModelLabelGroupDefinition } from "@/types/api/types.gen";
import type { ModelAnnotationKey, ModelLabelGroupId } from "@/types/semantic-types.gen";
import { modelDetailInfoFromCatalogItem } from "@/utils/modelDetailInfo";
import type { ModelCatalogViewItem } from "../hooks/useModelCatalog";
import { ModelAnnotationPopover } from "./ModelAnnotationDialog";
import type { ModelLibraryTableRowAnnotation } from "./ModelLibraryTableRow";
import { ModelLibraryTableRowDetails } from "./ModelLibraryTableRowDetails";

type ModelLibraryCompactCardProps = {
  item: ModelCatalogViewItem;
  labelDefinitions: ModelLabelDefinition[];
  labelGroupsById: Map<ModelLabelGroupId, ModelLabelGroupDefinition>;
  isBulkSelectionMode: boolean;
  isSelected: boolean;
  onToggleSelected: (key: ModelAnnotationKey, checked: boolean) => void;
  annotation: ModelLibraryTableRowAnnotation;
};

export const ModelLibraryCompactCard = ({
  item,
  labelDefinitions,
  labelGroupsById,
  isBulkSelectionMode,
  isSelected,
  onToggleSelected,
  annotation,
}: ModelLibraryCompactCardProps) => {
  const { t } = useTranslation();
  const displayName = item.annotation?.alias || item.displayName;

  return (
    <article
      className="border-b border-border py-4 last:border-b-0"
      data-testid="virtua-model-library-row"
      data-model-key={item.canonicalModelKey}
    >
      <div className="mb-3 flex items-start gap-3">
        {isBulkSelectionMode ? (
          <Checkbox
            checked={isSelected}
            onCheckedChange={(checked) => onToggleSelected(item.canonicalModelKey, checked === true)}
            aria-label={t("models.library.table.selectModel", { name: displayName })}
          />
        ) : null}
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2 font-medium">
            <span>{displayName}</span>
            {item.annotation?.favorite ? <Star className="h-4 w-4 fill-current text-amber-500" /> : null}
          </div>
          <p className="mt-1 break-all font-mono text-xs text-muted-foreground">{item.canonicalModelKey}</p>
        </div>
        <ModelAnnotationPopover
          open={annotation.annotationOpen}
          onOpenChange={(open) => annotation.onAnnotationOpenChange(item.canonicalModelKey, open)}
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
              annotation.onSaveAnnotation(preferenceKey ?? item.canonicalModelKey, preference),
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
      </div>
      <ModelLibraryTableRowDetails item={item} labelGroupsById={labelGroupsById} />
    </article>
  );
};
