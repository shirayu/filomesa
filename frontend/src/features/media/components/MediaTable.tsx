import { Loader2 } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { TableStateRow } from "@/components/layout/body";
import { Button } from "@/components/ui/button";
import { Table, TableBody } from "@/components/ui/table";
import { ROUTES } from "@/constants/routes.gen";
import type { MediaPurpose, MediaResponseItem, MediaSortOrder, UserMediaItemStatus } from "@/types/api/types.gen";
import { MediaTableHeader } from "./MediaTableHeader";
import { MediaTableRow } from "./MediaTableRow";

export type MediaTableSortFilters = {
  sort: MediaSortOrder;
  onSortChange: (sort: MediaSortOrder) => void;
  status: UserMediaItemStatus | null;
  onStatusChange: (status: UserMediaItemStatus | null) => void;
  purpose: MediaPurpose | null;
  onPurposeChange: (purpose: MediaPurpose | null) => void;
};

export type MediaTableRowActions = {
  formatDisplay: (value: string) => string;
  onPreview: (item: MediaResponseItem) => void;
  onDownload: (item: MediaResponseItem) => void;
  onDelete: (item: MediaResponseItem) => void;
  onViewReferences: (item: MediaResponseItem) => void;
};

type MediaTablePagination = {
  isFetchingNextPage: boolean;
  hasNextPage: boolean | undefined;
  onFetchNextPage: () => void;
};

type MediaTableProps = {
  items: MediaResponseItem[];
  isLoading: boolean;
  error: unknown;
  sortFilters: MediaTableSortFilters;
  rowActions: MediaTableRowActions;
  pagination: MediaTablePagination;
};

export function MediaTable({ items, isLoading, error, sortFilters, rowActions, pagination }: MediaTableProps) {
  const { t } = useTranslation();
  const { isFetchingNextPage, hasNextPage, onFetchNextPage } = pagination;
  const isFiltered = sortFilters.status !== null || sortFilters.purpose !== null;

  return (
    <>
      <div className="rounded-lg border border-border/70 bg-card shadow-sm">
        <Table responsiveMode="scroll" aria-label={t("media.tableLabel")}>
          <MediaTableHeader {...sortFilters} />
          <TableBody>
            {isLoading ? (
              <TableStateRow colSpan={7} variant="loading">
                <Loader2 className="mx-auto h-6 w-6 animate-spin" />
                <span className="mt-2 block">{t("media.loading")}</span>
              </TableStateRow>
            ) : error ? (
              <TableStateRow colSpan={7} variant="error">
                {t("media.loadError")}
              </TableStateRow>
            ) : items.length === 0 ? (
              <TableStateRow colSpan={7} variant="empty">
                {isFiltered ? (
                  <>
                    <span className="block">{t("media.emptyFiltered.message")}</span>
                    <Button
                      variant="outline"
                      size="sm"
                      className="mt-3"
                      onClick={() => {
                        sortFilters.onStatusChange(null);
                        sortFilters.onPurposeChange(null);
                      }}
                    >
                      {t("media.emptyFiltered.clear")}
                    </Button>
                  </>
                ) : (
                  <>
                    <span className="block">{t("media.emptyLibrary.message")}</span>
                    <Button asChild variant="outline" size="sm" className="mt-3">
                      <Link to={ROUTES.CHAT}>{t("media.emptyLibrary.openChat")}</Link>
                    </Button>
                  </>
                )}
              </TableStateRow>
            ) : (
              items.map((item) => <MediaTableRow key={item.media_asset_id} item={item} {...rowActions} />)
            )}
          </TableBody>
        </Table>
      </div>
      {hasNextPage && (
        <div className="mt-4 flex justify-center">
          <Button variant="outline" onClick={onFetchNextPage} disabled={isFetchingNextPage}>
            {isFetchingNextPage ? t("media.loadingMore") : t("media.loadMore")}
          </Button>
        </div>
      )}
    </>
  );
}
