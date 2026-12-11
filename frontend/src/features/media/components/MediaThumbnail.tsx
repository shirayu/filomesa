import { FileText, ImageOff, Music, Play, ZoomIn } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import type { MediaResponseItem } from "@/types/api/types.gen";

interface MediaThumbnailProps {
  item: MediaResponseItem;
  onPreview?: (item: MediaResponseItem) => void;
}

export function MediaThumbnail({ item, onPreview }: MediaThumbnailProps) {
  const { t } = useTranslation();
  const [isLoaded, setIsLoaded] = useState(false);
  const [hasError, setHasError] = useState(false);
  const label = t("media.thumbnail.preview", { name: item.display_name });
  const displayName = item.display_name;

  if (item.purpose === "audio") {
    const audioThumbnail = (
      <>
        <Music
          className="size-7 text-muted-foreground transition-transform duration-200 group-hover:scale-110"
          aria-hidden="true"
        />
        <span className="pointer-events-none absolute inset-0 flex items-center justify-center bg-black/0 transition-colors duration-200 group-hover:bg-black/25 group-focus-visible:bg-black/25">
          <Play
            className="size-5 fill-white text-white opacity-0 transition-opacity duration-200 group-hover:opacity-100 group-focus-visible:opacity-100"
            aria-hidden="true"
          />
        </span>
      </>
    );
    return onPreview ? (
      <button
        type="button"
        className="group relative flex size-16 cursor-pointer items-center justify-center overflow-hidden rounded-md bg-muted transition-transform duration-200 hover:scale-105 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
        onClick={() => onPreview(item)}
        aria-label={t("media.thumbnail.play", { name: displayName })}
      >
        {audioThumbnail}
      </button>
    ) : (
      <div
        className="flex size-16 items-center justify-center rounded-md bg-muted text-muted-foreground"
        title={displayName}
      >
        <Music className="size-7" aria-hidden="true" />
      </div>
    );
  }

  if (item.purpose === "document") {
    return (
      <div
        className="flex size-16 items-center justify-center rounded-md bg-muted text-muted-foreground"
        title={displayName}
      >
        <FileText className="size-7" aria-hidden="true" />
      </div>
    );
  }

  return (
    <button
      type="button"
      className="group relative flex size-16 cursor-zoom-in items-center justify-center overflow-hidden rounded-md bg-muted transition-transform duration-200 hover:scale-105 hover:ring-2 hover:ring-primary/60 hover:ring-offset-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
      onClick={() => onPreview?.(item)}
      aria-label={label}
    >
      {!isLoaded && !hasError && <span className="absolute inset-0 animate-pulse bg-muted-foreground/15" />}
      {item.preview_url && !hasError ? (
        <img
          src={item.preview_url}
          alt=""
          className={`size-16 object-cover transition-[opacity,transform] duration-200 group-hover:scale-105 ${isLoaded ? "opacity-100" : "opacity-0"}`}
          draggable={false}
          decoding="async"
          onLoad={() => setIsLoaded(true)}
          onError={() => setHasError(true)}
        />
      ) : (
        <ImageOff className="size-6 text-muted-foreground" />
      )}
      <span className="pointer-events-none absolute inset-0 flex items-center justify-center bg-black/0 transition-colors duration-200 group-hover:bg-black/25 group-focus-visible:bg-black/25">
        <ZoomIn
          className="size-5 text-white opacity-0 drop-shadow transition-opacity duration-200 group-hover:opacity-100 group-focus-visible:opacity-100"
          aria-hidden="true"
        />
      </span>
    </button>
  );
}
