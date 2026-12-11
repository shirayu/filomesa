import { AudioLines, FileText, ImageIcon, Library, Loader2, RefreshCw } from "lucide-react";
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { VList } from "virtua";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import {
  classifyMediaItem,
  MEDIA_SELECTION_REASON,
  type MediaSelectionReason,
} from "@/features/chat/attachments/mediaSelection";
import { useUserMedia } from "@/hooks/useUserMedia";
import type { MediaResponseItem } from "@/types/api/types.gen";
import type { MediaAssetId } from "@/types/semantic-types.gen";

type MediaLibraryPickerProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  selectedAssetIds: ReadonlySet<MediaAssetId>;
  onSelect: (item: MediaResponseItem) => void;
  getItemDisabledReason?: (item: MediaResponseItem) => MediaSelectionReason | null;
};

type MediaLibraryItemProps = {
  item: MediaResponseItem;
  selected: boolean;
  getItemDisabledReason?: (item: MediaResponseItem) => MediaSelectionReason | null;
  onSelect: (item: MediaResponseItem) => void;
};

type MediaLibraryRow = MediaResponseItem[];

const renderMediaThumbnail = (item: MediaResponseItem) => {
  if (item.purpose === "audio") {
    return <AudioLines className="mx-6 size-6 shrink-0 text-muted-foreground" aria-hidden="true" />;
  }
  if (item.purpose === "document") {
    return <FileText className="mx-6 size-6 shrink-0 text-muted-foreground" aria-hidden="true" />;
  }
  return item.preview_url ? (
    <img src={item.preview_url} alt="" className="size-16 shrink-0 rounded object-cover" draggable={false} />
  ) : (
    <ImageIcon className="mx-6 size-6 shrink-0 text-muted-foreground" aria-hidden="true" />
  );
};

const mediaTypeLabel = (purpose: MediaResponseItem["purpose"], t: ReturnType<typeof useTranslation>["t"]) => {
  if (purpose === "vision") return t("chat.attachment.mediaImage");
  if (purpose === "audio") return t("chat.attachment.mediaAudio");
  return t("chat.attachment.mediaDocument");
};

const mediaStateLabel = (state: MediaResponseItem["state"], t: ReturnType<typeof useTranslation>["t"]) => {
  switch (state) {
    case "temporary":
      return t("chat.attachment.mediaState.temporary");
    case "persistent":
      return t("chat.attachment.mediaState.persistent");
    case "deleting":
      return t("chat.attachment.mediaState.deleting");
    case "quarantined":
      return t("chat.attachment.mediaState.quarantined");
    default:
      state satisfies never;
      return state;
  }
};

const mediaReasonLabel = (reason: MediaSelectionReason, t: ReturnType<typeof useTranslation>["t"]) => {
  switch (reason) {
    case MEDIA_SELECTION_REASON.ALREADY_ATTACHED:
      return t("chat.attachment.mediaUnavailable.already_attached");
    case MEDIA_SELECTION_REASON.NOT_PERSISTENT:
      return t("chat.attachment.mediaUnavailable.not_persistent");
    case MEDIA_SELECTION_REASON.MISSING_CONTENT_TYPE:
      return t("chat.attachment.mediaUnavailable.missing_content_type");
    case MEDIA_SELECTION_REASON.UNSUPPORTED_PURPOSE:
      return t("chat.attachment.mediaUnavailable.unsupported_purpose");
    case MEDIA_SELECTION_REASON.UNSUPPORTED_MIME:
      return t("chat.attachment.mediaUnavailable.unsupported_mime");
    case MEDIA_SELECTION_REASON.MODEL_UNSUPPORTED:
      return t("chat.attachment.mediaUnavailable.model_unsupported");
    case MEDIA_SELECTION_REASON.MAX_COUNT:
      return t("chat.attachment.mediaUnavailable.max_count");
    case MEDIA_SELECTION_REASON.SIZE_LIMIT:
      return t("chat.attachment.mediaUnavailable.size_limit");
    default:
      reason satisfies never;
      return reason;
  }
};

const MediaLibraryItem = ({ item, selected, getItemDisabledReason, onSelect }: MediaLibraryItemProps) => {
  const { t } = useTranslation();
  const staticReason = classifyMediaItem(item);
  const reason = selected
    ? MEDIA_SELECTION_REASON.ALREADY_ATTACHED
    : (staticReason ?? getItemDisabledReason?.(item) ?? null);
  const detailReason =
    reason && reason !== MEDIA_SELECTION_REASON.ALREADY_ATTACHED ? mediaReasonLabel(reason, t) : null;
  const title = detailReason ? `${item.display_name} — ${detailReason}` : item.display_name;
  return (
    <Button
      type="button"
      variant="outline"
      className="group h-auto min-h-20 justify-start gap-3 p-2 text-left hover:border-primary/60 hover:bg-primary/5 hover:text-foreground disabled:pointer-events-auto disabled:cursor-not-allowed disabled:opacity-60 disabled:grayscale disabled:bg-muted disabled:border-transparent disabled:hover:border-transparent disabled:hover:bg-muted disabled:hover:text-inherit"
      disabled={reason !== null}
      onClick={() => onSelect(item)}
      aria-pressed={selected}
      title={title}
    >
      {renderMediaThumbnail(item)}
      <span className="min-w-0">
        <span className="block truncate text-sm font-medium group-disabled:text-muted-foreground">
          {item.display_name}
        </span>
        <span className="block text-xs text-muted-foreground">
          {mediaTypeLabel(item.purpose, t)} · {mediaStateLabel(item.state, t)}
        </span>
        {selected && (
          <span className="block text-xs text-muted-foreground">{t("chat.attachment.mediaAlreadyAttached")}</span>
        )}
        {detailReason && (
          <span className="block text-xs text-muted-foreground">{t("chat.attachment.mediaUnsupported")}</span>
        )}
      </span>
    </Button>
  );
};

export const MediaLibraryPicker = ({
  open,
  onOpenChange,
  selectedAssetIds,
  onSelect,
  getItemDisabledReason,
}: MediaLibraryPickerProps) => {
  const { t } = useTranslation();
  const [listResetVersion, setListResetVersion] = useState(0);
  const { items, isLoading, error, fetchNextPage, hasNextPage, isFetchingNextPage, refetch } = useUserMedia({
    enabled: open,
  });
  const rows = useMemo<MediaLibraryRow[]>(() => {
    const nextRows: MediaLibraryRow[] = [];
    for (let index = 0; index < items.length; index += 2) {
      nextRows.push(items.slice(index, index + 2));
    }
    return nextRows;
  }, [items]);
  const listKey = `${listResetVersion}`;

  const handleRetry = () => {
    setListResetVersion((version) => version + 1);
    void refetch();
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      {/* lint: dialog-purpose - picker; lint: modal-template-exempt - media library selection workspace */}
      <DialogContent className="flex h-[min(85vh,40rem)] max-h-[85vh] w-[min(96vw,48rem)] flex-col gap-0 p-0">
        <DialogHeader className="border-b border-border px-4 py-3">
          <DialogTitle className="flex items-center gap-2">
            <Library className="size-4" />
            {t("chat.attachment.mediaLibrary")}
          </DialogTitle>
        </DialogHeader>
        <div className="min-h-0 flex-1 px-4 pt-4">
          {isLoading && (
            <div
              className="flex h-full items-center justify-center gap-2 p-8 text-sm text-muted-foreground"
              role="status"
            >
              <Loader2 className="size-4 animate-spin" />
              {t("chat.attachment.mediaLibraryLoading")}
            </div>
          )}
          {error && !isLoading && (
            <div
              className="flex h-full flex-col items-center justify-center gap-3 p-8 text-center text-sm text-destructive"
              role="alert"
            >
              <p>{t("chat.attachment.mediaLibraryError")}</p>
              <Button type="button" variant="outline" size="sm" onClick={handleRetry}>
                <RefreshCw className="size-4" />
                {t("common.actions.retry")}
              </Button>
            </div>
          )}
          {!isLoading && !error && rows.length === 0 && (
            <p className="flex h-full items-center justify-center p-8 text-center text-sm text-muted-foreground">
              {t("chat.attachment.mediaLibraryEmpty")}
            </p>
          )}
          {!isLoading && !error && rows.length > 0 && (
            <VList key={listKey} data={rows} className="h-full" data-testid="virtua-media-picker-scroll-owner">
              {(row) => (
                <div
                  key={row.map((item) => item.media_asset_id).join(",")}
                  className="grid grid-cols-1 gap-2 pb-2 sm:grid-cols-2"
                >
                  {row.map((item) => (
                    <div
                      key={item.media_asset_id}
                      data-testid="virtua-media-picker-row"
                      data-media-asset-id={item.media_asset_id}
                    >
                      <MediaLibraryItem
                        item={item}
                        selected={selectedAssetIds.has(item.media_asset_id)}
                        getItemDisabledReason={getItemDisabledReason}
                        onSelect={onSelect}
                      />
                    </div>
                  ))}
                </div>
              )}
            </VList>
          )}
        </div>
        {hasNextPage && !error && (
          <div className="flex shrink-0 justify-center px-4 pb-4 pt-2">
            <Button type="button" variant="outline" onClick={() => void fetchNextPage()} disabled={isFetchingNextPage}>
              {isFetchingNextPage && <Loader2 className="size-4 animate-spin" />}
              {t("chat.attachment.mediaLoadMore")}
            </Button>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
};
