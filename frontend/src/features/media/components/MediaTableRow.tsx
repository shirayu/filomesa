import { Download } from "lucide-react";
import { Fragment, useId } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { DeleteTriggerButton } from "@/components/ui/delete-trigger-button";
import { MediaExpirationTimer } from "@/components/ui/media-expiration-timer";
import { Popover, PopoverCloseButton, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { SurfaceIconButton } from "@/components/ui/surface-icon-button";
import { TableCell, TableRow } from "@/components/ui/table";
import type { MediaResponseItem } from "@/types/api/types.gen";
import { formatBytes } from "@/utils/formatBytes";
import { MediaStatusBadge } from "./MediaStatusBadge";
import { MediaThumbnail } from "./MediaThumbnail";

interface MediaTableRowProps {
  item: MediaResponseItem;
  formatDisplay: (value: string) => string;
  onPreview: (item: MediaResponseItem) => void;
  onDownload: (item: MediaResponseItem) => void;
  onDelete: (item: MediaResponseItem) => void;
  onViewReferences: (item: MediaResponseItem) => void;
}

export function MediaTableRow({
  item,
  formatDisplay,
  onPreview,
  onDownload,
  onDelete,
  onViewReferences,
}: MediaTableRowProps) {
  const { t } = useTranslation();
  const displayName = item.display_name;
  const isInUse = item.status === "in_use";
  const hasSizeDetails = item.source_size_bytes != null || item.variants.length > 0;
  const deleteDescriptionTarget = useId();
  const deleteDescription =
    item.referenced_session_count > 0
      ? t("media.tooltip.inUseCount", { count: item.referenced_session_count })
      : t("media.tooltip.inUse");

  return (
    <TableRow data-testid="virtua-media-table-row" data-media-asset-id={item.media_asset_id}>
      <TableCell className="w-20 p-2">
        <MediaThumbnail
          item={item}
          onPreview={item.purpose === "vision" || item.purpose === "audio" ? onPreview : undefined}
        />
      </TableCell>
      <TableCell className="min-w-0 max-w-[18rem]">
        <p className="min-w-0 truncate text-sm font-medium" title={displayName}>
          {displayName}
        </p>
        {item.content_type && (
          <span className="mt-1 inline-flex rounded bg-muted px-1.5 py-0.5 text-[10px] text-muted-foreground">
            {item.content_type}
          </span>
        )}
        <span className="mt-1 block text-xs text-muted-foreground md:hidden">
          <span className="sr-only">{t("media.columns.modified")}: </span>
          {formatDisplay(item.created_at)}
        </span>
      </TableCell>
      <TableCell className="w-32 whitespace-nowrap">
        <MediaStatusBadge
          status={item.status}
          referencedSessionCount={item.referenced_session_count}
          displayName={item.display_name}
          onViewReferences={() => onViewReferences(item)}
        />
      </TableCell>
      <TableCell className="w-28 text-sm whitespace-nowrap text-right tabular-nums">
        {hasSizeDetails ? (
          <Popover>
            <PopoverTrigger asChild>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="min-h-11 px-1 py-1 font-normal tabular-nums underline decoration-dotted underline-offset-2"
                aria-label={t("media.actions.viewSizeDetails", { name: displayName })}
              >
                {formatBytes(item.stored_size_bytes)}
              </Button>
            </PopoverTrigger>
            <PopoverContent className="w-64" align="end">
              <PopoverCloseButton closeLabel={t("common.actions.close")} />
              <h3 className="mb-2 pr-6 text-sm font-semibold">{t("media.details.sizeTitle")}</h3>
              <dl className="grid grid-cols-[auto_auto] gap-x-3 gap-y-1 text-xs tabular-nums">
                {item.source_size_bytes != null && (
                  <>
                    <dt className="text-muted-foreground">{t("media.tooltip.originalUploadSize")}</dt>
                    <dd className="text-right">{formatBytes(item.source_size_bytes)}</dd>
                  </>
                )}
                {item.variants.map((variant) => (
                  <Fragment key={variant.kind}>
                    <dt className="text-muted-foreground">
                      {t(`media.variantKind.${variant.kind}`, { defaultValue: variant.kind })}
                    </dt>
                    <dd className="text-right">{formatBytes(variant.size_bytes)}</dd>
                  </Fragment>
                ))}
              </dl>
            </PopoverContent>
          </Popover>
        ) : (
          <span>{formatBytes(item.stored_size_bytes)}</span>
        )}
      </TableCell>
      <TableCell className="hidden w-36 text-sm text-muted-foreground whitespace-nowrap md:table-cell">
        {formatDisplay(item.created_at)}
      </TableCell>
      <TableCell className="hidden w-28 text-sm whitespace-nowrap lg:table-cell">
        {item.expires_at ? (
          <MediaExpirationTimer expiresAt={item.expires_at} className="text-amber-600 dark:text-amber-400" />
        ) : (
          <span className="text-muted-foreground">-</span>
        )}
      </TableCell>
      <TableCell className="w-20">
        <div className="flex items-center justify-end gap-1">
          <SurfaceIconButton size="icon-sm" onClick={() => onDownload(item)} aria-label={t("media.actions.download")}>
            <Download className="h-4 w-4" />
          </SurfaceIconButton>
          {isInUse ? (
            <>
              <DeleteTriggerButton
                size="icon-sm"
                disabled
                aria-label={t("media.actions.delete")}
                aria-describedby={deleteDescriptionTarget}
              />
              <span id={deleteDescriptionTarget} className="sr-only">
                {deleteDescription}
              </span>
            </>
          ) : (
            <DeleteTriggerButton
              size="icon-sm"
              onClick={() => onDelete(item)}
              aria-label={t("media.actions.delete")}
              data-testid="media-delete-button"
            />
          )}
        </div>
      </TableCell>
    </TableRow>
  );
}
