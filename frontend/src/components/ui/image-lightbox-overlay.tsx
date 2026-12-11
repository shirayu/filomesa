import { X } from "lucide-react";
import { type ReactNode, useEffect } from "react";
import { createPortal } from "react-dom";
import { cn } from "@/lib/utils";

interface ImageLightboxOverlayProps {
  imageUrl: string | null;
  imageAlt: string;
  dialogLabel: string;
  closeLabel: string;
  onClose: () => void;
  onImageError?: () => void;
  fallback?: ReactNode;
}

export function ImageLightboxOverlay({
  imageUrl,
  imageAlt,
  dialogLabel,
  closeLabel,
  onClose,
  onImageError,
  fallback,
}: ImageLightboxOverlayProps) {
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [onClose]);

  return createPortal(
    // biome-ignore lint/a11y/useKeyWithClickEvents: lightbox backdrop click to close
    <div
      className={cn(
        "fixed inset-0 z-[9999] flex items-center justify-center bg-black/85 p-4 cursor-zoom-out animate-in fade-in duration-200",
      )}
      onClick={(e) => {
        e.stopPropagation();
        if (e.target === e.currentTarget) onClose();
      }}
      onPointerUp={(e) => e.stopPropagation()}
      onPointerDown={(e) => e.stopPropagation()}
      role="dialog"
      aria-modal="true"
      aria-label={dialogLabel}
    >
      <button
        type="button"
        onClick={(e) => {
          e.stopPropagation();
          onClose();
        }}
        onPointerUp={(e) => e.stopPropagation()}
        onPointerDown={(e) => e.stopPropagation()}
        className="absolute top-4 right-4 z-10 flex h-10 w-10 items-center justify-center rounded-full border border-white/20 bg-white/10 text-white hover:bg-white/25 active:scale-95 hover:scale-105 transition-all cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-white/50 shadow-lg"
        aria-label={closeLabel}
      >
        <X className="h-5 w-5" aria-hidden="true" />
      </button>
      {imageUrl ? (
        <img
          src={imageUrl}
          alt={imageAlt}
          className="max-h-[95vh] max-w-[95vw] rounded object-contain select-none cursor-default"
          loading="lazy"
          draggable={false}
          onError={onImageError}
        />
      ) : (
        fallback
      )}
    </div>,
    document.body,
  );
}
