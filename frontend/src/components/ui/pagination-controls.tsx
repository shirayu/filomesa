import { ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight } from "lucide-react";
import type { ReactNode } from "react";
import { Button } from "@/components/ui/button";

type PaginationItem = number | "ellipsis-start" | "ellipsis-end";

const MAX_VISIBLE_PAGE_ITEMS = 7;
const EDGE_PAGE_ITEM_COUNT = 5;
const FIRST_PAGE_EDGE_THRESHOLD = 3;
const MIN_PAGE_COUNT_FOR_EDGE_CONTROLS = 3;
const EDGE_NAVIGATION_THRESHOLD = 4;

const getPageItems = (page: number, totalPages: number): PaginationItem[] => {
  if (totalPages <= MAX_VISIBLE_PAGE_ITEMS) return Array.from({ length: totalPages }, (_, index) => index);

  if (page <= FIRST_PAGE_EDGE_THRESHOLD) {
    return [...Array.from({ length: EDGE_PAGE_ITEM_COUNT }, (_, index) => index), "ellipsis-end", totalPages - 1];
  }
  if (page >= totalPages - EDGE_NAVIGATION_THRESHOLD) {
    return [
      0,
      "ellipsis-start",
      ...Array.from({ length: EDGE_PAGE_ITEM_COUNT }, (_, index) => totalPages - EDGE_PAGE_ITEM_COUNT + index),
    ];
  }

  return [0, "ellipsis-start", page - 1, page, page + 1, "ellipsis-end", totalPages - 1];
};

interface PaginationControlsProps {
  totalPages: number;
  page: number;
  isDisabled: boolean;
  totalCount: number;
  onChange: (page: number) => void;
  afterControls?: ReactNode;
  labels: {
    resultsCount: (count: number) => string;
    pageNumber: (page: number) => string;
    ellipsis: string;
    first: string;
    previous: string;
    next: string;
    last: string;
  };
}

export const PaginationControls = ({
  totalPages,
  page,
  isDisabled,
  totalCount,
  onChange,
  afterControls,
  labels,
}: PaginationControlsProps) => {
  const pageCount = Math.max(totalPages, 1);
  const currentPage = Math.min(Math.max(page, 0), pageCount - 1);

  return (
    <div className="mt-4 flex flex-wrap items-center justify-between gap-3 text-sm" data-testid="pagination-controls">
      <div className="flex min-w-0 flex-wrap items-center gap-2">
        <div className="flex shrink-0 items-center gap-2">
          {pageCount >= MIN_PAGE_COUNT_FOR_EDGE_CONTROLS && (
            <Button
              variant="outline"
              size="sm"
              onClick={() => onChange(0)}
              disabled={currentPage === 0 || isDisabled}
              aria-label={labels.first}
            >
              <ChevronsLeft className="h-4 w-4" />
              <span className="sr-only">{labels.first}</span>
            </Button>
          )}
          <Button
            variant="outline"
            size="sm"
            onClick={() => onChange(Math.max(currentPage - 1, 0))}
            disabled={currentPage === 0 || isDisabled}
            aria-label={labels.previous}
          >
            <ChevronLeft className="h-4 w-4" />
            <span className="sr-only">{labels.previous}</span>
          </Button>
          <div className="flex items-center gap-1">
            {getPageItems(currentPage, pageCount).map((item) =>
              typeof item !== "number" ? (
                <span key={item} className="px-1 text-muted-foreground">
                  <span aria-hidden="true">…</span>
                  <span className="sr-only">{labels.ellipsis}</span>
                </span>
              ) : (
                <Button
                  key={item}
                  variant={item === currentPage ? "default" : "outline"}
                  size="sm"
                  className="h-9 min-w-9 px-2"
                  onClick={() => onChange(item)}
                  disabled={isDisabled}
                  aria-current={item === currentPage ? "page" : undefined}
                  aria-label={labels.pageNumber(item + 1)}
                >
                  {item + 1}
                </Button>
              ),
            )}
          </div>
          <Button
            variant="outline"
            size="sm"
            onClick={() => onChange(Math.min(currentPage + 1, pageCount - 1))}
            disabled={isDisabled || currentPage >= pageCount - 1}
            aria-label={labels.next}
          >
            <ChevronRight className="h-4 w-4" />
            <span className="sr-only">{labels.next}</span>
          </Button>
          {pageCount >= MIN_PAGE_COUNT_FOR_EDGE_CONTROLS && (
            <Button
              variant="outline"
              size="sm"
              onClick={() => onChange(pageCount - 1)}
              disabled={isDisabled || currentPage >= pageCount - 1}
              aria-label={labels.last}
            >
              <ChevronsRight className="h-4 w-4" />
              <span className="sr-only">{labels.last}</span>
            </Button>
          )}
        </div>
      </div>
      <div className="flex min-w-0 flex-wrap items-center justify-end gap-2">
        <div className="whitespace-nowrap text-muted-foreground">{labels.resultsCount(totalCount)}</div>
        {afterControls}
      </div>
    </div>
  );
};
