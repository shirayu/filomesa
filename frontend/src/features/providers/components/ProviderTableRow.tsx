import { MoreHorizontal, Pencil, Trash2 } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { DeleteTriggerButton } from "@/components/ui/delete-trigger-button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { SurfaceIconButton } from "@/components/ui/surface-icon-button";
import { TableCell, TableRow } from "@/components/ui/table";
import { ProviderRuntimeStatusCell } from "@/features/providers/components/ProviderRuntimeStatusCell";
import { useDateTime } from "@/lib/datetime";
import { PROVIDER_DEFAULTS } from "@/types/api/contracts.gen";
import type { ProviderResponse } from "@/types/api/types.gen";

interface ProviderTableRowProps {
  provider: ProviderResponse;
  onEdit: (provider: ProviderResponse) => void;
  onDelete: (provider: ProviderResponse) => void;
}

export const ProviderTableRow = ({ provider, onEdit, onDelete }: ProviderTableRowProps) => {
  const { t } = useTranslation();
  const { formatDisplay } = useDateTime();

  const getStatusBadgeVariant = (isActive: boolean | undefined) => {
    return isActive ? "default" : "outline";
  };

  const isActive = provider.is_active ?? PROVIDER_DEFAULTS.is_active;
  const actionsLabel = t("common.labels.actions");

  const renderDesktopActions = () => (
    <div className="hidden flex-wrap justify-end gap-2 sm:flex">
      <SurfaceIconButton
        size="sm"
        onClick={() => onEdit(provider)}
        aria-label={t("common.actions.edit")}
        title={t("common.actions.edit")}
      >
        <Pencil className="h-4 w-4" />
      </SurfaceIconButton>
      <DeleteTriggerButton size="sm" onClick={() => onDelete(provider)} aria-label={t("common.actions.delete")} />
    </div>
  );

  const renderMobileActions = () => (
    <div className="flex justify-end sm:hidden">
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button
            variant="ghost"
            size="icon"
            aria-label={actionsLabel}
            title={actionsLabel}
            data-testid="provider-actions-menu"
          >
            <MoreHorizontal className="size-4" aria-hidden="true" />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          <DropdownMenuItem onSelect={() => onEdit(provider)}>
            <Pencil />
            {t("common.actions.edit")}
          </DropdownMenuItem>
          <DropdownMenuItem onSelect={() => onDelete(provider)}>
            <Trash2 />
            {t("common.actions.delete")}
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </div>
  );

  return (
    <TableRow>
      <TableCell className="hidden break-all font-medium sm:table-cell">{provider.id}</TableCell>
      <TableCell className="min-w-0 break-words">{provider.name}</TableCell>
      <TableCell className="hidden md:table-cell">
        <Badge variant="secondary">{provider.provider_type}</Badge>
      </TableCell>
      <TableCell className="hidden min-w-0 max-w-[200px] break-all sm:table-cell" title={provider.base_url}>
        {provider.base_url}
      </TableCell>
      <TableCell className="whitespace-nowrap">
        <Badge variant={getStatusBadgeVariant(isActive)}>
          {isActive ? t("common.status.active") : t("common.status.inactive")}
        </Badge>
      </TableCell>
      <TableCell className="hidden lg:table-cell">
        {provider.created_at ? formatDisplay(provider.created_at) : "N/A"}
      </TableCell>
      <TableCell className="hidden lg:table-cell">
        <ProviderRuntimeStatusCell providerId={provider.id} />
      </TableCell>
      <TableCell className="whitespace-nowrap text-right">
        {renderDesktopActions()}
        {renderMobileActions()}
      </TableCell>
    </TableRow>
  );
};
