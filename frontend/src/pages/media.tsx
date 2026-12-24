import { RefreshCw } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { ListPageTemplate, PageTemplateSection } from "@/components/layout/page-templates";
import { RouteDisplayIcon } from "@/components/RouteDisplayIcon";
import { Button } from "@/components/ui/button";
import { TooltipProvider } from "@/components/ui/tooltip";
import { getRouteDisplayIcon, getRouteDisplayTone } from "@/constants/route-meta";
import { ROUTES } from "@/constants/routes.gen";
import { MediaBulkActions } from "@/features/media/components/MediaBulkActions";
import { MediaConfirmDialog } from "@/features/media/components/MediaConfirmDialog";
import { MediaImageLightbox } from "@/features/media/components/MediaImageLightbox";
import { MediaReferencesDialog } from "@/features/media/components/MediaReferencesDialog";
import { MediaSummaryCards } from "@/features/media/components/MediaSummaryCards";
import { MediaTable } from "@/features/media/components/MediaTable";
import {
  useCleanupMedia,
  useDeleteMedia,
  useDeletePendingMedia,
  useUserMedia,
} from "@/features/media/hooks/useUserMedia";
import type { MediaConfirmAction } from "@/features/media/types/mediaActions";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import { useAuth } from "@/hooks/auth/useAuth";
import { useNotificationActions } from "@/hooks/useNotifications";
import { usePageTitle } from "@/hooks/usePageTitle";
import { useDateTime } from "@/lib/datetime";
import { downloadUrl } from "@/lib/downloadFile";
import { MEDIA_ERROR_CODE } from "@/types/api/contracts.gen";
import type { MediaPurpose, MediaResponseItem, MediaSortOrder, UserMediaItemStatus } from "@/types/api/types.gen";
import { parseErrorResponse } from "@/types/errorResponse";

const MEDIA_IN_USE_ERROR_CODE = MEDIA_ERROR_CODE.MEDIA_IN_USE;

export function MyMediaPage() {
  const { t } = useTranslation();
  const { handleError } = useApiErrorHandler("media");
  usePageTitle(t("media.title"));
  const { formatDisplay } = useDateTime();
  const { user } = useAuth();
  const { notify } = useNotificationActions();
  const MediaIcon = getRouteDisplayIcon(ROUTES.MEDIA);
  const mediaTone = getRouteDisplayTone(ROUTES.MEDIA);
  const adminMediaTone = getRouteDisplayTone(ROUTES.ADMIN_MEDIA_ROOT);

  const [status, setStatus] = useState<UserMediaItemStatus | null>(null);
  const [purpose, setPurpose] = useState<MediaPurpose | null>(null);
  const [sort, setSort] = useState<MediaSortOrder>("created_desc");
  const [previewItem, setPreviewItem] = useState<MediaResponseItem | null>(null);
  const [referencesItem, setReferencesItem] = useState<MediaResponseItem | null>(null);
  const { items, summary, isLoading, error, fetchNextPage, hasNextPage, isFetchingNextPage, refetch } = useUserMedia({
    status,
    purpose,
    sort,
  });
  const deleteMedia = useDeleteMedia();
  const deletePendingMedia = useDeletePendingMedia();
  const cleanupMedia = useCleanupMedia();

  const [confirmAction, setConfirmAction] = useState<MediaConfirmAction | null>(null);

  const orphanedItems = items.filter((i) => i.status === "unreferenced");
  const pendingItems = items.filter((i) => i.status === "temporary");
  const orphanedCount = orphanedItems.length;
  const pendingCount = pendingItems.length;

  const handleDownload = (item: MediaResponseItem) => {
    downloadUrl(item.download_url);
  };

  const handleDeleteItem = (item: MediaResponseItem) => {
    setPreviewItem(null);
    setConfirmAction(item.status === "temporary" ? { kind: "deletePending", item } : { kind: "deleteItem", item });
  };

  const executeConfirmAction = async (action: MediaConfirmAction): Promise<void> => {
    if (action.kind === "deleteItem") {
      await deleteMedia.mutateAsync([action.item.media_asset_id]);
      notify({ kind: "user-message", level: "success", source: "media", message: t("media.success.deleted") });
      return;
    }
    if (action.kind === "deletePending") {
      await deletePendingMedia.mutateAsync([action.item.media_asset_id]);
      notify({ kind: "user-message", level: "success", source: "media", message: t("media.success.deleted") });
      return;
    }

    if (action.kind === "cleanupPending") {
      const keys = pendingItems.map((i) => i.media_asset_id);
      const result = await deletePendingMedia.mutateAsync(keys);
      notify({
        kind: "user-message",
        level: "success",
        source: "media",
        message: t("media.success.cleaned", { count: result.deleted_asset_ids.length }),
      });
      return;
    }
    const result = await cleanupMedia.mutateAsync(false);
    notify({
      kind: "user-message",
      level: "success",
      source: "media",
      message: t("media.success.cleaned", { count: result.deleted_count }),
    });
  };

  const handleConfirmError = (err: unknown, action: MediaConfirmAction) => {
    const errorResponse = parseErrorResponse(err);
    const fallbackOperationMessage =
      errorResponse?.error_code === MEDIA_IN_USE_ERROR_CODE
        ? t("media.errors.deleteInUse")
        : action.kind === "cleanupUnused" || action.kind === "cleanupPending"
          ? t("media.errors.cleanupFailed")
          : t("media.errors.deleteFailed");
    handleError(err, fallbackOperationMessage, undefined, "client-coded");
  };

  const handleConfirm = async () => {
    if (!confirmAction) return;
    try {
      await executeConfirmAction(confirmAction);
    } catch (err) {
      handleConfirmError(err, confirmAction);
    } finally {
      setConfirmAction(null);
    }
  };

  return (
    <ListPageTemplate
      header={{
        title: t("media.title"),
        icon: MediaIcon,
        iconClassName: mediaTone.icon,
        iconSurfaceClassName: mediaTone.surface,
      }}
      actions={
        <>
          <Button variant="outline" size="sm" asChild>
            <Link to={ROUTES.SETTINGS_MEDIA_ROOT}>{t("media.settingsLink")}</Link>
          </Button>
          {user?.role === "admin" && (
            <Button variant="outline" size="sm" asChild>
              <Link to={ROUTES.ADMIN_MEDIA_ROOT}>
                <RouteDisplayIcon route={ROUTES.ADMIN_MEDIA_ROOT} className={`h-4 w-4 mr-1 ${adminMediaTone.icon}`} />
                {t("media.adminMediaLink")}
              </Link>
            </Button>
          )}
          <Button variant="outline" size="sm" onClick={() => refetch()} disabled={isLoading}>
            <RefreshCw className={`h-4 w-4 mr-1 ${isLoading ? "animate-spin" : ""}`} />
            {t("common.actions.refresh")}
          </Button>
        </>
      }
    >
      <PageTemplateSection>
        <TooltipProvider>
          <MediaSummaryCards summary={summary} />
          <MediaBulkActions
            orphanedCount={orphanedCount}
            pendingCount={pendingCount}
            onConfirmAction={setConfirmAction}
          />
          <MediaTable
            items={items}
            isLoading={isLoading}
            error={error}
            sortFilters={{
              sort,
              onSortChange: setSort,
              status,
              onStatusChange: setStatus,
              purpose,
              onPurposeChange: setPurpose,
            }}
            rowActions={{
              formatDisplay,
              onPreview: setPreviewItem,
              onDownload: handleDownload,
              onDelete: handleDeleteItem,
              onViewReferences: setReferencesItem,
            }}
            pagination={{
              isFetchingNextPage,
              hasNextPage,
              onFetchNextPage: () => void fetchNextPage(),
            }}
          />
        </TooltipProvider>
      </PageTemplateSection>

      <MediaConfirmDialog
        action={confirmAction}
        onOpenChange={(open) => {
          if (!open) setConfirmAction(null);
        }}
        onConfirm={() => void handleConfirm()}
      />
      <MediaImageLightbox
        item={previewItem}
        onOpenChange={(open) => {
          if (!open) setPreviewItem(null);
        }}
      />
      <MediaReferencesDialog
        item={referencesItem}
        open={referencesItem !== null}
        onOpenChange={(open) => {
          if (!open) setReferencesItem(null);
        }}
      />
    </ListPageTemplate>
  );
}
