import { lazy, Suspense } from "react";
import type { MediaSelectionReason } from "@/features/chat/attachments/mediaSelection";
import type { MediaResponseItem } from "@/types/api/types.gen";
import type { MediaAssetId } from "@/types/semantic-types.gen";

const MediaLibraryPicker = lazy(() =>
  import("@/features/chat/components/MediaLibraryPicker").then((module) => ({ default: module.MediaLibraryPicker })),
);

const createSelectedEditMediaAssetIds = ({
  retainedAssetIds,
  pendingAssetIds,
  libraryAssetIds,
}: {
  retainedAssetIds: readonly MediaAssetId[];
  pendingAssetIds: readonly MediaAssetId[];
  libraryAssetIds: readonly MediaAssetId[];
}): ReadonlySet<MediaAssetId> => new Set([...retainedAssetIds, ...pendingAssetIds, ...libraryAssetIds]);

type InlineMessageEditorMediaLibraryProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  assets: {
    retainedAssetIds: readonly MediaAssetId[];
    pendingAssetIds: readonly MediaAssetId[];
    libraryAssetIds: readonly MediaAssetId[];
  };
  onSelect: (item: MediaResponseItem) => void;
  getItemDisabledReason?: (item: MediaResponseItem) => MediaSelectionReason | null;
};

export const InlineMessageEditorMediaLibrary = ({
  open,
  onOpenChange,
  assets: { retainedAssetIds, pendingAssetIds, libraryAssetIds },
  onSelect,
  getItemDisabledReason,
}: InlineMessageEditorMediaLibraryProps) => {
  const selectedAssetIds = createSelectedEditMediaAssetIds({ retainedAssetIds, pendingAssetIds, libraryAssetIds });
  return (
    <Suspense fallback={null}>
      {open && (
        <MediaLibraryPicker
          open={open}
          onOpenChange={onOpenChange}
          selectedAssetIds={selectedAssetIds}
          onSelect={onSelect}
          getItemDisabledReason={getItemDisabledReason}
        />
      )}
    </Suspense>
  );
};
