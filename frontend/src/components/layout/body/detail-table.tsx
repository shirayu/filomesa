import type { ReactNode } from "react";
import { Table, TableBody, TableCell, TableHead, TableRow } from "@/components/ui/table";
import { cn } from "@/lib/utils";
import { SURFACE_LAYOUT } from "../layout-tokens";

type PageDetailTableRowProps = {
  label: ReactNode;
  value: ReactNode;
  labelClassName?: string;
  valueClassName?: string;
};

type PageDetailTableProps = {
  children: ReactNode;
  label?: string;
  className?: string;
};

export function PageDetailTable({ children, label, className }: PageDetailTableProps) {
  return (
    <div className={cn(SURFACE_LAYOUT.detailTable.container, className)}>
      <Table responsiveMode="fit" aria-label={label} className={SURFACE_LAYOUT.detailTable.table}>
        <TableBody>{children}</TableBody>
      </Table>
    </div>
  );
}

export function PageDetailTableRow({ label, value, labelClassName, valueClassName }: PageDetailTableRowProps) {
  return (
    <TableRow>
      <TableHead scope="row" className={cn(SURFACE_LAYOUT.detailTable.label, labelClassName)}>
        {label}
      </TableHead>
      <TableCell className={cn(SURFACE_LAYOUT.detailTable.value, valueClassName)}>{value}</TableCell>
    </TableRow>
  );
}
