import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  type AcceptedAudioAttachment,
  type AttachmentIngestionResult,
  type AttachmentInputItem,
  ingestAudioAttachmentItems,
} from "@/features/chat/attachments/attachmentIngestion";
import { normalizeAttachmentUploadError } from "@/features/chat/attachments/uploadError";
import { usePendingMediaCleanup } from "@/features/chat/hooks/usePendingMediaCleanup";
import {
  type EditAttachmentOrderEntry,
  type EditPendingAudio,
  extractAudioParts,
  getAudioPartIdentity,
  pendingEditAttachmentKey,
} from "@/features/chat/messages/editing";
import { uploadAudio } from "@/features/chat/services/audioAttachmentService";
import { deletePendingMedia } from "@/features/chat/services/imageAttachmentService";
import { AUDIO_MAX_BYTES } from "@/types/api/contracts.gen";
import type { Message, RenderableInputAudioPart } from "@/types/chat";
import type { ClientAttachmentId } from "@/types/local-ids";
import type { AudioPartIdentity } from "@/types/semantic-types.gen";
import {
  canSaveEditAudioAttachments,
  createPendingEditAudio,
  getKnownOriginalBytes,
  getPendingKeys,
  markEditAudioFailed,
  markEditAudioNeedsReupload,
  markEditAudioUploaded,
  markEditAudioUploading,
  pendingEditAudioToPart,
  revokePendingPreviews,
} from "./messageEditAudioAttachmentUtils";
import type { EditAudioAttachmentActions, EditAudioAttachmentState } from "./useMessageEditAudioAttachments.types";

export function useMessageEditAudioAttachments(
  options: { onPendingAdded?: (entries: readonly EditAttachmentOrderEntry[]) => void } = {},
): {
  state: EditAudioAttachmentState;
  actions: EditAudioAttachmentActions;
} {
  const { onPendingAdded } = options;
  const [retainedAudioParts, setRetainedAudioParts] = useState<RenderableInputAudioPart[]>([]);
  const [pendingAudios, setPendingAudios] = useState<EditPendingAudio[]>([]);
  const pendingRef = useRef<EditPendingAudio[]>([]);
  const generationRef = useRef(0);
  const controllersRef = useRef(new Map<ClientAttachmentId, AbortController>());
  const { flushPendingDeleteKeys } = usePendingMediaCleanup();
  const knownTotalBytes = getKnownOriginalBytes(retainedAudioParts, pendingAudios);

  const updatePending = useCallback((update: (current: EditPendingAudio[]) => EditPendingAudio[]) => {
    const next = update(pendingRef.current);
    pendingRef.current = next;
    setPendingAudios(next);
  }, []);

  const invalidateUploads = useCallback(() => {
    generationRef.current += 1;
    for (const controller of controllersRef.current.values()) controller.abort();
    controllersRef.current.clear();
  }, []);
  const getGeneration = useCallback(() => generationRef.current, []);

  const cleanupCurrent = useCallback(async (revoke: boolean) => {
    const audios = pendingRef.current;
    pendingRef.current = [];
    setPendingAudios([]);
    if (revoke) revokePendingPreviews(audios);
    const keys = getPendingKeys(audios);
    if (keys.length > 0) await deletePendingMedia(keys);
  }, []);

  const begin = useCallback(
    (message: Message) => {
      invalidateUploads();
      void cleanupCurrent(true);
      setRetainedAudioParts(extractAudioParts(message));
    },
    [cleanupCurrent, invalidateUploads],
  );

  const uploadOne = useCallback(
    async (item: EditPendingAudio, generation: number) => {
      const controller = new AbortController();
      controllersRef.current.set(item.clientId, controller);
      try {
        const uploaded = await uploadAudio(item.blob, item.mimeType, { signal: controller.signal });
        controllersRef.current.delete(item.clientId);
        if (
          generation !== generationRef.current ||
          !pendingRef.current.some((audio) => audio.clientId === item.clientId)
        ) {
          await deletePendingMedia([uploaded.pendingKey]);
          return;
        }
        updatePending((current) =>
          current.map((audio) => (audio.clientId === item.clientId ? markEditAudioUploaded(audio, uploaded) : audio)),
        );
      } catch (error) {
        controllersRef.current.delete(item.clientId);
        if (generation !== generationRef.current || controller.signal.aborted) return;
        const normalized = normalizeAttachmentUploadError(error);
        if (normalized.failureKind === "aborted") return;
        updatePending((current) =>
          current.map((audio) => (audio.clientId === item.clientId ? markEditAudioFailed(audio, normalized) : audio)),
        );
      }
    },
    [updatePending],
  );

  const ingest = useCallback(
    async (inputItems: readonly AttachmentInputItem[]): Promise<AttachmentIngestionResult<AcceptedAudioAttachment>> => {
      const result = await ingestAudioAttachmentItems(inputItems, {
        currentCount: retainedAudioParts.length + pendingRef.current.length,
        currentOriginalBytes: getKnownOriginalBytes(retainedAudioParts, pendingRef.current),
      });
      const pendingItems = result.accepted.map(({ file, mimeType, format }) =>
        createPendingEditAudio(file, mimeType, format),
      );
      if (pendingItems.length === 0) return result;
      onPendingAdded?.(
        pendingItems.map(({ clientId }) => ({
          key: pendingEditAttachmentKey("audio", clientId),
          kind: "audio" as const,
        })),
      );
      pendingRef.current = [...pendingRef.current, ...pendingItems];
      setPendingAudios(pendingRef.current);
      const generation = generationRef.current;
      void Promise.all(pendingItems.map((item) => uploadOne(item, generation)));
      return result;
    },
    [onPendingAdded, retainedAudioParts, uploadOne],
  );

  const removeRetained = useCallback((identity: AudioPartIdentity) => {
    setRetainedAudioParts((current) => current.filter((part) => getAudioPartIdentity(part) !== identity));
  }, []);

  const removePending = useCallback((clientId: ClientAttachmentId) => {
    controllersRef.current.get(clientId)?.abort();
    controllersRef.current.delete(clientId);
    const target = pendingRef.current.find((audio) => audio.clientId === clientId);
    if (!target) return;
    pendingRef.current = pendingRef.current.filter((audio) => audio.clientId !== clientId);
    setPendingAudios(pendingRef.current);
    URL.revokeObjectURL(target.previewUrl);
    if (target.pendingKey) void deletePendingMedia([target.pendingKey]);
  }, []);

  const retryPending = useCallback(
    async (clientId: ClientAttachmentId) => {
      const audio = pendingRef.current.find((item) => item.clientId === clientId);
      if (!audio || (audio.state !== "failed" && audio.state !== "needs_reupload")) return;
      if (audio.state === "failed" && !audio.retryable) return;
      updatePending((current) =>
        current.map((item) =>
          item.clientId === clientId ? { ...markEditAudioUploading(item), pendingKey: null } : item,
        ),
      );
      await uploadOne(
        {
          ...markEditAudioUploading(audio),
          pendingKey: null,
        },
        generationRef.current,
      );
    },
    [updatePending, uploadOne],
  );

  const reuploadNeeded = useCallback(async (): Promise<boolean> => {
    const generation = generationRef.current;
    const audios = pendingRef.current.filter((audio) => audio.state === "needs_reupload");
    if (audios.length === 0) return true;
    updatePending((current) =>
      current.map((audio) => (audio.state === "needs_reupload" ? markEditAudioUploading(audio) : audio)),
    );
    await Promise.all(
      audios.map((audio) => uploadOne({ ...audio, state: "uploading", pendingKey: null, uploadId: null }, generation)),
    );
    return pendingRef.current.every((audio) => audio.state === "uploaded");
  }, [updatePending, uploadOne]);

  const buildAudioParts = useCallback(async (): Promise<RenderableInputAudioPart[] | null> => {
    if (!(await reuploadNeeded())) return null;
    const current = pendingRef.current;
    if (current.some((audio) => audio.state !== "uploaded" || !audio.pendingKey)) return null;
    return [...retainedAudioParts, ...current.map(pendingEditAudioToPart)];
  }, [retainedAudioParts, reuploadNeeded]);

  const saveSucceeded = useCallback(
    (generation?: number) => {
      if (generation !== undefined && generation !== generationRef.current) return;
      invalidateUploads();
      const audios = pendingRef.current;
      pendingRef.current = [];
      setPendingAudios([]);
      revokePendingPreviews(audios);
    },
    [invalidateUploads],
  );

  const saveFailed = useCallback(
    async (generation?: number) => {
      if (generation !== undefined && generation !== generationRef.current) return;
      invalidateUploads();
      const invalidatedGeneration = generationRef.current;
      const audios = pendingRef.current;
      await deletePendingMedia(getPendingKeys(audios));
      if (generationRef.current !== invalidatedGeneration) return;
      updatePending((current) => current.map(markEditAudioNeedsReupload));
    },
    [invalidateUploads, updatePending],
  );

  const discard = useCallback(async () => {
    invalidateUploads();
    await cleanupCurrent(true);
    setRetainedAudioParts([]);
  }, [cleanupCurrent, invalidateUploads]);

  useEffect(
    () => () => {
      invalidateUploads();
      const audios = pendingRef.current;
      revokePendingPreviews(audios);
      void deletePendingMedia(getPendingKeys(audios));
    },
    [invalidateUploads],
  );

  useEffect(() => {
    const flushPendingMedia = () => {
      const audios = pendingRef.current;
      revokePendingPreviews(audios);
      flushPendingDeleteKeys(getPendingKeys(audios));
    };
    window.addEventListener("pagehide", flushPendingMedia);
    // lint: navigation-leave-guard-exempt - flushes pending media cleanup without blocking navigation
    window.addEventListener("beforeunload", flushPendingMedia);
    return () => {
      window.removeEventListener("pagehide", flushPendingMedia);
      window.removeEventListener("beforeunload", flushPendingMedia);
    };
  }, [flushPendingDeleteKeys]);

  const exceedsLimit = knownTotalBytes > AUDIO_MAX_BYTES;
  const isUploading = pendingAudios.some((audio) => audio.state === "uploading");
  const canSave = canSaveEditAudioAttachments(retainedAudioParts.length, pendingAudios, exceedsLimit, isUploading);
  const actions = useMemo(
    () => ({
      getGeneration,
      begin,
      ingest,
      removeRetained,
      removePending,
      retryPending,
      buildAudioParts,
      saveSucceeded,
      saveFailed,
      discard,
    }),
    [
      ingest,
      begin,
      buildAudioParts,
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
        retainedAudioParts,
        pendingAudios,
        isUploading,
        knownTotalBytes,
        exceedsLimit,
        canSave,
      }),
      [canSave, exceedsLimit, isUploading, knownTotalBytes, pendingAudios, retainedAudioParts],
    ),
    actions,
  };
}
