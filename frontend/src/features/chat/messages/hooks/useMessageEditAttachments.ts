import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  type AttachmentIngestionResult,
  type AttachmentInputItem,
  ingestAttachmentItems,
} from "@/features/chat/attachments/attachmentIngestion";
import { normalizeAttachmentUploadError } from "@/features/chat/attachments/uploadError";
import type { ClientImageResizeStrategy } from "@/features/chat/hooks/internal/imageResize";
import { usePendingMediaCleanup } from "@/features/chat/hooks/usePendingMediaCleanup";
import {
  type EditAttachmentOrderEntry,
  type EditPendingImage,
  extractImageParts,
  getImagePartIdentity,
  pendingEditAttachmentKey,
} from "@/features/chat/messages/editing";
import { deletePendingMedia, uploadVisionImage } from "@/features/chat/services/imageAttachmentService";
import { IMAGE_TOTAL_MAX_BYTES } from "@/types/api/contracts.gen";
import type { ClientImageResizePolicy } from "@/types/api/types.gen";
import type { Message, RenderableImagePart } from "@/types/chat";
import type { ClientAttachmentId } from "@/types/local-ids";
import type { ImagePartIdentity } from "@/types/semantic-types.gen";
import {
  canSaveEditAttachments,
  createPendingEditImage,
  getKnownOriginalBytes,
  getPendingKeys,
  markEditImageFailed,
  markEditImageNeedsReupload,
  markEditImageUploaded,
  markEditImageUploading,
  pendingEditImageToPart,
  revokePendingPreviews,
} from "./messageEditAttachmentUtils";
import type { EditAttachmentActions, EditAttachmentState } from "./useMessageEditAttachments.types";

export function useMessageEditAttachments(options: {
  client_image_resize_effective: boolean;
  client_image_resize_policy?: ClientImageResizePolicy;
  client_image_resize_strategy?: ClientImageResizeStrategy;
  onPendingAdded?: (entries: readonly EditAttachmentOrderEntry[]) => void;
}): {
  state: EditAttachmentState;
  actions: EditAttachmentActions;
} {
  const { client_image_resize_effective, client_image_resize_policy, client_image_resize_strategy, onPendingAdded } =
    options;
  const [retainedImageParts, setRetainedImageParts] = useState<RenderableImagePart[]>([]);
  const [pendingImages, setPendingImages] = useState<EditPendingImage[]>([]);
  const pendingRef = useRef<EditPendingImage[]>([]);
  const generationRef = useRef(0);
  const controllersRef = useRef(new Map<ClientAttachmentId, AbortController>());
  const { flushPendingDeleteKeys } = usePendingMediaCleanup();
  const knownTotalBytes = getKnownOriginalBytes(retainedImageParts, pendingImages);
  const updatePending = useCallback((update: (current: EditPendingImage[]) => EditPendingImage[]) => {
    const next = update(pendingRef.current);
    pendingRef.current = next;
    setPendingImages(next);
  }, []);

  const invalidateUploads = useCallback(() => {
    generationRef.current += 1;
    for (const controller of controllersRef.current.values()) controller.abort();
    controllersRef.current.clear();
  }, []);
  const getGeneration = useCallback(() => generationRef.current, []);
  const cleanupCurrent = useCallback(async (revoke: boolean) => {
    const images = pendingRef.current;
    pendingRef.current = [];
    setPendingImages([]);
    if (revoke) revokePendingPreviews(images);
    const keys = getPendingKeys(images);
    if (keys.length > 0) await deletePendingMedia(keys);
  }, []);

  const begin = useCallback(
    (message: Message) => {
      invalidateUploads();
      void cleanupCurrent(true);
      setRetainedImageParts(extractImageParts(message));
    },
    [cleanupCurrent, invalidateUploads],
  );

  const uploadOne = useCallback(
    async (item: EditPendingImage, generation: number) => {
      const controller = new AbortController();
      controllersRef.current.set(item.clientId, controller);
      try {
        const uploaded = await uploadVisionImage(item.blob, item.mimeType, {
          client_image_resize_effective,
          client_image_resize_policy,
          client_image_resize_strategy,
          signal: controller.signal,
        });
        controllersRef.current.delete(item.clientId);
        if (
          generation !== generationRef.current ||
          !pendingRef.current.some((image) => image.clientId === item.clientId)
        ) {
          await deletePendingMedia([uploaded.pendingKey]);
          return;
        }
        updatePending((current) =>
          current.map((image) => (image.clientId === item.clientId ? markEditImageUploaded(image, uploaded) : image)),
        );
      } catch (error) {
        controllersRef.current.delete(item.clientId);
        if (generation !== generationRef.current || controller.signal.aborted) return;
        const normalized = normalizeAttachmentUploadError(error);
        if (normalized.failureKind === "aborted") return;
        updatePending((current) =>
          current.map((image) => (image.clientId === item.clientId ? markEditImageFailed(image, normalized) : image)),
        );
      }
    },
    [updatePending, client_image_resize_effective, client_image_resize_policy, client_image_resize_strategy],
  );

  const ingest = useCallback(
    async (inputItems: readonly AttachmentInputItem[]): Promise<AttachmentIngestionResult> => {
      const result = await ingestAttachmentItems(inputItems, {
        currentCount: retainedImageParts.length + pendingRef.current.length,
        currentOriginalBytes: getKnownOriginalBytes(retainedImageParts, pendingRef.current),
      });
      const pendingItems = result.accepted.map(createPendingEditImage);
      if (pendingItems.length === 0) return result;
      onPendingAdded?.(
        pendingItems.map(({ clientId }) => ({
          key: pendingEditAttachmentKey("image", clientId),
          kind: "image" as const,
        })),
      );
      pendingRef.current = [...pendingRef.current, ...pendingItems];
      setPendingImages(pendingRef.current);
      const generation = generationRef.current;
      void Promise.all(pendingItems.map((item) => uploadOne(item, generation)));
      return result;
    },
    [onPendingAdded, retainedImageParts, uploadOne],
  );

  const removeRetained = useCallback((identity: ImagePartIdentity) => {
    setRetainedImageParts((current) => current.filter((part) => getImagePartIdentity(part) !== identity));
  }, []);

  const removePending = useCallback((clientId: ClientAttachmentId) => {
    controllersRef.current.get(clientId)?.abort();
    controllersRef.current.delete(clientId);
    const target = pendingRef.current.find((image) => image.clientId === clientId);
    if (!target) return;
    pendingRef.current = pendingRef.current.filter((image) => image.clientId !== clientId);
    setPendingImages(pendingRef.current);
    URL.revokeObjectURL(target.previewUrl);
    if (target.pendingKey) void deletePendingMedia([target.pendingKey]);
  }, []);

  const retryPending = useCallback(
    async (clientId: ClientAttachmentId) => {
      const image = pendingRef.current.find((item) => item.clientId === clientId);
      if (!image || (image.state !== "failed" && image.state !== "needs_reupload")) return;
      if (image.state === "failed" && !image.retryable) return;
      updatePending((current) =>
        current.map((item) =>
          item.clientId === clientId ? { ...markEditImageUploading(item), pendingKey: null } : item,
        ),
      );
      await uploadOne(
        {
          ...markEditImageUploading(image),
          pendingKey: null,
        },
        generationRef.current,
      );
    },
    [updatePending, uploadOne],
  );

  const reuploadNeeded = useCallback(async (): Promise<boolean> => {
    const generation = generationRef.current;
    const images = pendingRef.current.filter((image) => image.state === "needs_reupload");
    if (images.length === 0) return true;
    updatePending((current) =>
      current.map((image) => (image.state === "needs_reupload" ? markEditImageUploading(image) : image)),
    );
    await Promise.all(
      images.map((image) => uploadOne({ ...image, state: "uploading", pendingKey: null, uploadId: null }, generation)),
    );
    return pendingRef.current.every((image) => image.state === "uploaded");
  }, [updatePending, uploadOne]);

  const buildImageParts = useCallback(async (): Promise<RenderableImagePart[] | null> => {
    if (!(await reuploadNeeded())) return null;
    const current = pendingRef.current;
    if (current.some((image) => image.state !== "uploaded" || !image.pendingKey)) return null;
    return [...retainedImageParts, ...current.map(pendingEditImageToPart)];
  }, [retainedImageParts, reuploadNeeded]);

  const saveSucceeded = useCallback(
    (generation?: number) => {
      if (generation !== undefined && generation !== generationRef.current) return;
      invalidateUploads();
      const images = pendingRef.current;
      pendingRef.current = [];
      setPendingImages([]);
      revokePendingPreviews(images);
    },
    [invalidateUploads],
  );

  const saveFailed = useCallback(
    async (generation?: number) => {
      if (generation !== undefined && generation !== generationRef.current) return;
      invalidateUploads();
      const invalidatedGeneration = generationRef.current;
      const images = pendingRef.current;
      await deletePendingMedia(getPendingKeys(images));
      if (generationRef.current !== invalidatedGeneration) return;
      updatePending((current) => current.map(markEditImageNeedsReupload));
    },
    [invalidateUploads, updatePending],
  );

  const discard = useCallback(async () => {
    invalidateUploads();
    await cleanupCurrent(true);
    setRetainedImageParts([]);
  }, [cleanupCurrent, invalidateUploads]);

  useEffect(
    () => () => {
      invalidateUploads();
      const images = pendingRef.current;
      revokePendingPreviews(images);
      void deletePendingMedia(getPendingKeys(images));
    },
    [invalidateUploads],
  );

  useEffect(() => {
    const flushPendingMedia = () => {
      const images = pendingRef.current;
      revokePendingPreviews(images);
      flushPendingDeleteKeys(getPendingKeys(images));
    };
    window.addEventListener("pagehide", flushPendingMedia);
    // lint: navigation-leave-guard-exempt - flushes pending media cleanup without blocking navigation
    window.addEventListener("beforeunload", flushPendingMedia);
    return () => {
      window.removeEventListener("pagehide", flushPendingMedia);
      window.removeEventListener("beforeunload", flushPendingMedia);
    };
  }, [flushPendingDeleteKeys]);

  const exceedsLimit = knownTotalBytes > IMAGE_TOTAL_MAX_BYTES;
  const isUploading = pendingImages.some((image) => image.state === "uploading");
  const canSave = canSaveEditAttachments(retainedImageParts.length, pendingImages, exceedsLimit, isUploading);
  const actions = useMemo(
    () => ({
      getGeneration,
      begin,
      ingest,
      removeRetained,
      removePending,
      retryPending,
      buildImageParts,
      saveSucceeded,
      saveFailed,
      discard,
    }),
    [
      ingest,
      begin,
      buildImageParts,
      discard,
      getGeneration,
      removePending,
      removeRetained,
      retryPending,
      saveFailed,
      saveSucceeded,
    ],
  );

  return {
    state: useMemo(
      () => ({
        retainedImageParts,
        pendingImages,
        isUploading,
        knownTotalBytes,
        exceedsLimit,
        canSave,
      }),
      [canSave, exceedsLimit, isUploading, knownTotalBytes, pendingImages, retainedImageParts],
    ),
    actions,
  };
}
