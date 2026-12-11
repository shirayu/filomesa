import { ImageOff, Music2 } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { ImageLightboxOverlay } from "@/components/ui/image-lightbox-overlay";
import { useRegisterModalActivity } from "@/components/ui/modal-activity";
import type { MediaResponseItem } from "@/types/api/types.gen";
import type { MediaAssetId } from "@/types/semantic-types.gen";
import type { TranslationFunction } from "@/types/translation";

interface MediaImageLightboxProps {
  item: MediaResponseItem | null;
  onOpenChange: (open: boolean) => void;
}

export function MediaImageLightbox({ item, onOpenChange }: MediaImageLightboxProps) {
  const { t } = useTranslation();
  const isOpen = item !== null;
  const [failedMediaAssetId, setFailedMediaAssetId] = useState<MediaAssetId | null>(null);
  const mediaAssetId = item?.media_asset_id;
  useRegisterModalActivity(isOpen);
  const hasError = mediaAssetId !== undefined && failedMediaAssetId === mediaAssetId;

  if (!isOpen) return null;

  const previewUrl = item.download_url || item.preview_url;
  const isAudio = item.purpose === "audio";
  const fallback = (
    <div className="flex min-h-48 min-w-48 flex-col items-center justify-center gap-3 rounded-xl bg-muted p-6 text-muted-foreground">
      {isAudio ? (
        <Music2 className="size-10" aria-hidden="true" />
      ) : (
        <ImageOff className="size-10" aria-hidden="true" />
      )}
      <span>{isAudio ? t("media.preview.audioUnavailable") : t("media.errors.previewFailed")}</span>
    </div>
  );
  const audioPreview =
    isAudio && !hasError && previewUrl ? (
      <MediaAudioPreview
        item={item}
        previewUrl={previewUrl}
        onError={() => setFailedMediaAssetId(item.media_asset_id)}
        t={t}
      />
    ) : undefined;

  return (
    <ImageLightboxOverlay
      imageUrl={isAudio || hasError ? null : previewUrl}
      imageAlt={item.display_name}
      dialogLabel={item.display_name}
      closeLabel={t("common.actions.close")}
      onClose={() => onOpenChange(false)}
      onImageError={() => setFailedMediaAssetId(item.media_asset_id)}
      fallback={audioPreview ?? fallback}
    />
  );
}

function MediaAudioPreview({
  item,
  previewUrl,
  onError,
  t,
}: {
  item: MediaResponseItem;
  previewUrl: string;
  onError: () => void;
  t: TranslationFunction;
}) {
  return (
    <div className="flex w-full max-w-xl flex-col items-center gap-4 rounded-xl border border-white/15 bg-background/95 p-6 text-foreground shadow-2xl">
      <div className="flex size-16 items-center justify-center rounded-full bg-primary/10 text-primary">
        <Music2 className="size-8" aria-hidden="true" />
      </div>
      <p className="max-w-full truncate text-center text-sm font-medium" title={item.display_name}>
        {item.display_name}
      </p>
      <audio
        controls
        preload="metadata"
        src={previewUrl}
        className="w-full"
        aria-label={t("media.preview.audioLabel", { name: item.display_name })}
        onError={onError}
      >
        <track kind="captions" label={item.display_name} />
      </audio>
    </div>
  );
}
