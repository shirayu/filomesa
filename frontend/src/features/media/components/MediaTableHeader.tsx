import { useTranslation } from "react-i18next";
import { FilterableTableHead, SortableTableHead, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { MediaPurpose, MediaSortOrder, UserMediaItemStatus } from "@/types/api/types.gen";

const NAME_SORTS: MediaSortOrder[] = ["name_asc"];
const SIZE_SORTS: MediaSortOrder[] = ["size_desc"];
const MODIFIED_SORTS: MediaSortOrder[] = ["created_desc", "created_asc"];

const ALL_STATUSES = "all";
const ALL_PURPOSES = "all";
const PURPOSE_FILTER_OPTIONS = [ALL_PURPOSES, "vision", "audio", "document"] as const satisfies readonly (
  | MediaPurpose
  | typeof ALL_PURPOSES
)[];
const STATUS_FILTER_OPTIONS = [ALL_STATUSES, "in_use", "unreferenced", "temporary"] as const satisfies readonly (
  | UserMediaItemStatus
  | typeof ALL_STATUSES
)[];

function sortDirectionFor(sort: MediaSortOrder, sorts: MediaSortOrder[]): "asc" | "desc" | null {
  if (!sorts.includes(sort)) return null;
  return sort.endsWith("_asc") ? "asc" : "desc";
}

function toggleSort(current: MediaSortOrder, sorts: MediaSortOrder[]): MediaSortOrder {
  const currentIndex = sorts.indexOf(current);
  if (currentIndex === -1) return sorts[0];
  return sorts[(currentIndex + 1) % sorts.length];
}

interface MediaTableHeaderProps {
  sort: MediaSortOrder;
  onSortChange: (sort: MediaSortOrder) => void;
  status: UserMediaItemStatus | null;
  onStatusChange: (status: UserMediaItemStatus | null) => void;
  purpose: MediaPurpose | null;
  onPurposeChange: (purpose: MediaPurpose | null) => void;
}

export function MediaTableHeader({
  sort,
  onSortChange,
  status,
  onStatusChange,
  purpose,
  onPurposeChange,
}: MediaTableHeaderProps) {
  const { t } = useTranslation();

  return (
    <TableHeader>
      <TableRow>
        <FilterableTableHead
          className="w-20"
          value={purpose ?? ALL_PURPOSES}
          onValueChange={(value) => onPurposeChange(value === ALL_PURPOSES ? null : value)}
          filterLabel={t("media.filter.purposeLabel")}
          options={[
            { value: PURPOSE_FILTER_OPTIONS[0], label: t("media.filter.allPurposes") },
            { value: PURPOSE_FILTER_OPTIONS[1], label: t("media.purpose.vision") },
            { value: PURPOSE_FILTER_OPTIONS[2], label: t("media.purpose.audio") },
            { value: PURPOSE_FILTER_OPTIONS[3], label: t("media.purpose.document") },
          ]}
        >
          <span className="sr-only">{t("media.columns.preview")}</span>
        </FilterableTableHead>
        <SortableTableHead
          sortDirection={sortDirectionFor(sort, NAME_SORTS)}
          onSort={() => onSortChange(toggleSort(sort, NAME_SORTS))}
        >
          {t("media.columns.name")}
        </SortableTableHead>
        <FilterableTableHead
          className="w-32"
          value={status ?? ALL_STATUSES}
          onValueChange={(value) => onStatusChange(value === ALL_STATUSES ? null : value)}
          filterLabel={t("media.filter.statusLabel")}
          options={[
            { value: STATUS_FILTER_OPTIONS[0], label: t("media.filter.all") },
            { value: STATUS_FILTER_OPTIONS[1], label: t("media.status.in_use") },
            { value: STATUS_FILTER_OPTIONS[2], label: t("media.status.unreferenced") },
            { value: STATUS_FILTER_OPTIONS[3], label: t("media.status.temporary") },
          ]}
        >
          {t("media.columns.status")}
        </FilterableTableHead>
        <SortableTableHead
          className="w-28"
          sortDirection={sortDirectionFor(sort, SIZE_SORTS)}
          onSort={() => onSortChange(toggleSort(sort, SIZE_SORTS))}
        >
          {t("media.columns.size")}
        </SortableTableHead>
        <SortableTableHead
          className="hidden w-36 md:table-cell"
          sortDirection={sortDirectionFor(sort, MODIFIED_SORTS)}
          onSort={() => onSortChange(toggleSort(sort, MODIFIED_SORTS))}
        >
          {t("media.columns.modified")}
        </SortableTableHead>
        <TableHead className="hidden w-28 lg:table-cell">{t("media.columns.expires")}</TableHead>
        <TableHead className="w-20">
          <span className="sr-only">{t("media.columns.actions")}</span>
        </TableHead>
      </TableRow>
    </TableHeader>
  );
}
