import { ArrowDown, ArrowUp, ChevronsUpDown, Filter } from "lucide-react";
import * as React from "react";

import { SURFACE_LAYOUT, TABLE_LAYOUT, type TableResponsiveMode } from "@/components/layout/layout-tokens";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { cn } from "@/lib/utils";

type TableProps = React.HTMLAttributes<HTMLTableElement> & {
  stickyHeader?: boolean;
  responsiveMode?: TableResponsiveMode;
};

const Table = React.forwardRef<HTMLTableElement, TableProps>(
  ({ className, stickyHeader = false, responsiveMode = TABLE_LAYOUT.defaultResponsiveMode, ...props }, ref) => (
    <div
      data-slot="table-container"
      data-responsive-mode={responsiveMode}
      className={cn(
        "relative w-full min-w-0",
        TABLE_LAYOUT.modes[responsiveMode].container,
        stickyHeader ? SURFACE_LAYOUT.table.stickyHeader : null,
      )}
    >
      <table
        ref={ref}
        className={cn("w-full caption-bottom text-sm", TABLE_LAYOUT.modes[responsiveMode].table, className)}
        {...props}
      />
    </div>
  ),
);
Table.displayName = "Table";

const TableHeader = React.forwardRef<HTMLTableSectionElement, React.HTMLAttributes<HTMLTableSectionElement>>(
  ({ className, ...props }, ref) => (
    <thead ref={ref} className={cn("[&_tr]:border-b [&_tr]:border-border", className)} {...props} />
  ),
);
TableHeader.displayName = "TableHeader";

const StickyTableHeader = React.forwardRef<HTMLTableSectionElement, React.HTMLAttributes<HTMLTableSectionElement>>(
  ({ className, ...props }, ref) => (
    <TableHeader ref={ref} className={cn(SURFACE_LAYOUT.table.stickyHeader, className)} {...props} />
  ),
);
StickyTableHeader.displayName = "StickyTableHeader";

const TableBody = React.forwardRef<HTMLTableSectionElement, React.HTMLAttributes<HTMLTableSectionElement>>(
  ({ className, ...props }, ref) => (
    <tbody ref={ref} className={cn("[&_tr:last-child]:border-0", className)} {...props} />
  ),
);
TableBody.displayName = "TableBody";

const TableFooter = React.forwardRef<HTMLTableSectionElement, React.HTMLAttributes<HTMLTableSectionElement>>(
  ({ className, ...props }, ref) => (
    <tfoot
      ref={ref}
      className={cn("border-t border-border bg-muted/50 font-medium [&>tr]:last:border-b-0", className)}
      {...props}
    />
  ),
);
TableFooter.displayName = "TableFooter";

const TableRow = React.forwardRef<HTMLTableRowElement, React.HTMLAttributes<HTMLTableRowElement>>(
  ({ className, ...props }, ref) => (
    <tr
      ref={ref}
      className={cn(
        "border-b border-border transition-colors hover:bg-muted/50 data-[state=selected]:bg-muted",
        className,
      )}
      {...props}
    />
  ),
);
TableRow.displayName = "TableRow";

type SelectableTableRowProps = Omit<React.HTMLAttributes<HTMLTableRowElement>, "onClick" | "onKeyDown"> & {
  selected?: boolean;
  selectable?: boolean;
  onSelect?: () => void;
};

const selectableRowInteractiveTargetSelector =
  "a, button, input, label, select, summary, textarea, [contenteditable='true'], [role='button'], [role='checkbox'], [role='combobox'], [role='link'], [role='switch'], [role='tab']";

const isSelectableRowInteractiveTarget = (target: EventTarget | null): boolean =>
  target instanceof Element && target.closest(selectableRowInteractiveTargetSelector) !== null;

const SelectableTableRow = React.forwardRef<HTMLTableRowElement, SelectableTableRowProps>(
  ({ className, selected = false, selectable = true, onSelect, ...props }, ref) => {
    const canSelect = selectable && onSelect !== undefined;

    return (
      <TableRow
        ref={ref}
        className={cn(
          canSelect && "cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
          className,
        )}
        data-state={canSelect && selected ? "selected" : undefined}
        aria-selected={canSelect ? selected : undefined}
        tabIndex={canSelect ? 0 : undefined}
        onClick={
          canSelect
            ? (event) => {
                if (!isSelectableRowInteractiveTarget(event.target)) onSelect();
              }
            : undefined
        }
        onKeyDown={
          canSelect
            ? (event) => {
                if (isSelectableRowInteractiveTarget(event.target)) return;
                if (event.key !== "Enter" && event.key !== " ") return;
                event.preventDefault();
                onSelect();
              }
            : undefined
        }
        {...props}
      />
    );
  },
);
SelectableTableRow.displayName = "SelectableTableRow";

const TableHead = React.forwardRef<HTMLTableCellElement, React.ThHTMLAttributes<HTMLTableCellElement>>(
  ({ className, ...props }, ref) => (
    <th
      ref={ref}
      className={cn(
        "h-12 px-4 text-left align-middle font-medium text-muted-foreground [&:has([role=checkbox])]:pr-0",
        className,
      )}
      {...props}
    />
  ),
);
TableHead.displayName = "TableHead";

type SortDirection = "asc" | "desc";

interface SortableTableHeadProps extends React.ThHTMLAttributes<HTMLTableCellElement> {
  sortDirection: SortDirection | null;
  onSort: () => void;
}

const SortableTableHead = React.forwardRef<HTMLTableCellElement, SortableTableHeadProps>(
  ({ className, sortDirection, onSort, children, ...props }, ref) => {
    const Icon = sortDirection === "asc" ? ArrowUp : sortDirection === "desc" ? ArrowDown : ChevronsUpDown;
    return (
      <TableHead
        ref={ref}
        className={className}
        aria-sort={sortDirection ? `${sortDirection}ending` : "none"}
        {...props}
      >
        <button type="button" onClick={onSort} className="inline-flex items-center gap-1 hover:text-foreground">
          {children}
          <Icon className={cn("size-3.5", sortDirection ? "text-foreground" : "text-muted-foreground/60")} />
        </button>
      </TableHead>
    );
  },
);
SortableTableHead.displayName = "SortableTableHead";

export interface FilterableTableHeadOption<Value extends string = string> {
  value: Value;
  label: string;
}

interface FilterableTableHeadProps<Value extends string> extends React.ThHTMLAttributes<HTMLTableCellElement> {
  value: Value;
  onValueChange: (value: Value) => void;
  options: readonly FilterableTableHeadOption<Value>[];
  filterLabel: string;
}

const FilterableTableHead = <Value extends string>({
  className,
  value,
  onValueChange,
  options,
  filterLabel,
  children,
  ref,
  ...props
}: FilterableTableHeadProps<Value> & { ref?: React.Ref<HTMLTableCellElement> }) => {
  const isFiltered = value !== options[0]?.value;
  const handleValueChange = (nextValue: string) => {
    const option = options.find(({ value: optionValue }) => optionValue === nextValue);
    if (option) {
      onValueChange(option.value);
    }
  };
  return (
    <TableHead ref={ref} className={className} {...props}>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <button
            type="button"
            className="inline-flex items-center gap-1 hover:text-foreground"
            aria-label={filterLabel}
          >
            {children}
            <Filter
              className={cn("size-3.5", isFiltered ? "fill-current text-foreground" : "text-muted-foreground/60")}
            />
          </button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start">
          <DropdownMenuRadioGroup value={value} onValueChange={handleValueChange}>
            {options.map((option) => (
              <DropdownMenuRadioItem key={option.value} value={option.value}>
                {option.label}
              </DropdownMenuRadioItem>
            ))}
          </DropdownMenuRadioGroup>
        </DropdownMenuContent>
      </DropdownMenu>
    </TableHead>
  );
};

const TableCell = React.forwardRef<HTMLTableCellElement, React.TdHTMLAttributes<HTMLTableCellElement>>(
  ({ className, ...props }, ref) => (
    <td ref={ref} className={cn("p-4 align-middle [&:has([role=checkbox])]:pr-0", className)} {...props} />
  ),
);
TableCell.displayName = "TableCell";

export {
  FilterableTableHead,
  SelectableTableRow,
  SortableTableHead,
  StickyTableHeader,
  Table,
  TableBody,
  TableCell,
  TableFooter,
  TableHead,
  TableHeader,
  TableRow,
};
