import type { ByteSize } from "@/types/semantic-types.gen";

export interface ClientImageResizeStrategy {
  maxSidePx: number;
  maxBytes: ByteSize;
  avifQualityRatio: number;
}

/**
 * Automatically resize the image using Canvas API if needed.
 */
export async function resizeImageIfNeeded(
  file: File,
  strategy: ClientImageResizeStrategy,
  signal?: AbortSignal,
): Promise<Blob> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    const objectUrl = URL.createObjectURL(file);
    let settled = false;
    let objectUrlRevoked = false;
    let canvas: HTMLCanvasElement | null = null;

    const revokeObjectUrl = () => {
      if (objectUrlRevoked) return;
      objectUrlRevoked = true;
      URL.revokeObjectURL(objectUrl);
    };

    const cleanup = () => {
      img.onload = null;
      img.onerror = null;
      signal?.removeEventListener("abort", onAbort);
      revokeObjectUrl();
    };

    const finish = (complete: () => void) => {
      if (settled) return;
      settled = true;
      cleanup();
      complete();
    };

    const onAbort = () => {
      if (settled) return;
      settled = true;
      cleanup();
      if (canvas) {
        canvas.width = 0;
        canvas.height = 0;
      }
      reject(new DOMException("Image preparation aborted", "AbortError"));
    };

    if (signal?.aborted) {
      onAbort();
      return;
    }
    signal?.addEventListener("abort", onAbort, { once: true });

    img.onload = () => {
      if (settled) return;
      img.onload = null;
      img.onerror = null;
      revokeObjectUrl();

      const { naturalWidth: w, naturalHeight: h } = img;
      const maxSide = Math.max(w, h);
      const needsResize = maxSide > strategy.maxSidePx || file.size > strategy.maxBytes;

      if (!needsResize) {
        finish(() => resolve(file));
        return;
      }

      const scale = Math.min(strategy.maxSidePx / maxSide, 1);
      const targetW = Math.round(w * scale);
      const targetH = Math.round(h * scale);

      canvas = document.createElement("canvas");
      canvas.width = targetW;
      canvas.height = targetH;
      const ctx = canvas.getContext("2d");
      if (!ctx) {
        finish(() => reject(new Error("Canvas context unavailable")));
        return;
      }

      ctx.drawImage(img, 0, 0, targetW, targetH);
      canvas.toBlob(
        (blob) => {
          if (settled) return;
          if (!blob) {
            finish(() => reject(new Error("Canvas toBlob failed")));
            return;
          }
          finish(() => resolve(blob));
        },
        "image/avif",
        strategy.avifQualityRatio,
      );
    };

    img.onerror = () => {
      finish(() => reject(new Error("Failed to load image")));
    };

    img.src = objectUrl;
  });
}
