import {
  type AcceptedAudioAttachment,
  type AttachmentIngestionResult,
  type AttachmentInputItem,
  classifyAttachmentKind,
  type DropAvailability,
} from "@/features/chat/attachments/attachmentIngestion";
import {
  type ExistingMediaAttachment,
  getExistingMediaAdmissionReason,
  mediaItemToPart,
} from "@/features/chat/attachments/mediaSelection";
import type {
  AttachedTextFile,
  SaveResult,
  TextAttachmentIngestionResult,
} from "@/features/chat/attachments/textFileIngestion";
import type { IngestionFeedbackResult } from "@/features/chat/attachments/useAttachmentIngestionFeedback";
import type { AttachedAudio } from "@/features/chat/hooks/useAudioAttachment.types";
import type { AttachedImage } from "@/features/chat/hooks/useImageAttachment.types";
import { IMAGE_MAX_PER_MESSAGE, USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type { ClientImageResizePolicy, MediaResponseItem, TextAttachmentPart } from "@/types/api/types.gen";
import type {
  LocalImagePartWithRepresentations,
  LocalInputAudioPartWithRepresentations,
  RenderableAttachmentPart,
} from "@/types/chat";
import type { ByteSize, ClientAttachmentId, MediaAssetId } from "@/types/semantic-types.gen";
import { sumByteSizes } from "@/utils/byteSize";
import type { ClientImageResizeStrategy } from "./internal/imageResize";

export interface UseComposerAttachmentsOptions {
  clientImageResizeEffective: boolean;
  clientImageResizePolicy?: ClientImageResizePolicy;
  clientImageResizeStrategy?: ClientImageResizeStrategy;
  messageTextMaxBytes: ByteSize | undefined;
  messageText: string;
  attachDisabled: boolean;
  imageAttachDisabled: boolean;
  audioAttachDisabled: boolean;
}

export type ComposerAttachment =
  | {
      kind: "image";
      clientId: ClientAttachmentId;
      item: AttachedImage;
    }
  | {
      kind: "audio";
      clientId: ClientAttachmentId;
      item: AttachedAudio;
    }
  | {
      kind: "text";
      clientId: ClientAttachmentId;
      item: AttachedTextFile;
    }
  | { kind: "existing"; clientId: ClientAttachmentId; item: ExistingMediaAttachment };

export interface UseComposerAttachmentsReturn {
  orderedAttachments: ComposerAttachment[];
  reorderAttachments: (fromIndex: number, toIndex: number) => void;
  addExistingMedia: (item: MediaResponseItem) => boolean;
  removeExistingMedia: (clientId: ClientAttachmentId) => void;
  removeImage: (clientId: ClientAttachmentId) => void;
  removeAudio: (clientId: ClientAttachmentId) => void;
  retryImageUpload: (clientId: ClientAttachmentId) => Promise<void>;
  retryAudioUpload: (clientId: ClientAttachmentId) => Promise<void>;
  removeTextFile: (clientId: ClientAttachmentId) => void;
  restoreTextFile: (clientId: ClientAttachmentId) => AttachedTextFile | null;
  editTextFile: (clientId: ClientAttachmentId, newText: string, newFilename: string) => SaveResult;
  prepareSend: (content: string) => { content: string; attachmentParts: RenderableAttachmentPart[] };
  clearAll: () => void;
  discardAll: () => void;
  handleItems: (items: readonly AttachmentInputItem[]) => void;
  attachPastedText: (text: string) => void;
  dropAvailability: DropAvailability;
  isAtImageLimit: boolean;
  getPendingKeys: () => MediaAssetId[];
  flushPendingDeleteKeys: (keys: readonly MediaAssetId[]) => void;
}

export interface ComposerAttachmentAdmissionState {
  imageCount: number;
  audioCount: number;
  imageBytes: ByteSize;
  assetIds: ReadonlySet<MediaAssetId>;
}

type ComposerAttachmentAdmissionContribution = {
  imageCount: number;
  audioCount: number;
  imageBytes: ByteSize[];
  assetId?: MediaAssetId;
};

export type ComposerIngestionDeps = {
  ingestImages: (items: readonly AttachmentInputItem[]) => Promise<AttachmentIngestionResult>;
  ingestAudios: (items: readonly AttachmentInputItem[]) => Promise<AttachmentIngestionResult<AcceptedAudioAttachment>>;
  ingestTextFiles: (items: readonly AttachmentInputItem[]) => Promise<TextAttachmentIngestionResult>;
  imageAttachDisabled: boolean;
  audioAttachDisabled: boolean;
};

export const reorderComposerAttachments = (
  attachments: readonly ComposerAttachment[],
  fromIndex: number,
  toIndex: number,
): ComposerAttachment[] => {
  if (
    fromIndex === toIndex ||
    fromIndex < 0 ||
    toIndex < 0 ||
    fromIndex >= attachments.length ||
    toIndex >= attachments.length
  )
    return [...attachments];
  const next = [...attachments];
  const [moved] = next.splice(fromIndex, 1);
  if (moved) next.splice(toIndex, 0, moved);
  return next;
};

const getComposerAttachmentAdmissionContribution = (
  attachment: ComposerAttachment,
): ComposerAttachmentAdmissionContribution => {
  if (attachment.kind === "image") {
    return {
      imageCount: 1,
      audioCount: 0,
      imageBytes: [attachment.item.originalSizeBytes],
      assetId: attachment.item.pendingKey ?? undefined,
    };
  }
  if (attachment.kind === "audio") {
    return {
      imageCount: 0,
      audioCount: 1,
      imageBytes: [],
      assetId: attachment.item.pendingKey ?? undefined,
    };
  }
  if (attachment.kind === "text") return { imageCount: 0, audioCount: 0, imageBytes: [] };
  return attachment.item.kind === "image"
    ? {
        imageCount: 1,
        audioCount: 0,
        imageBytes: [attachment.item.originalSizeBytes],
        assetId: attachment.item.assetId,
      }
    : { imageCount: 0, audioCount: 1, imageBytes: [], assetId: attachment.item.assetId };
};

export const getComposerAttachmentAdmissionState = (
  attachments: readonly ComposerAttachment[],
): ComposerAttachmentAdmissionState => {
  const imageBytes: ByteSize[] = [];
  const assetIds = new Set<MediaAssetId>();
  let imageCount = 0;
  let audioCount = 0;

  for (const attachment of attachments) {
    const contribution = getComposerAttachmentAdmissionContribution(attachment);
    imageCount += contribution.imageCount;
    audioCount += contribution.audioCount;
    imageBytes.push(...contribution.imageBytes);
    if (contribution.assetId) assetIds.add(contribution.assetId);
  }

  return { imageCount, audioCount, imageBytes: sumByteSizes(imageBytes), assetIds };
};

export const ingestComposerAttachmentItem = async (
  item: AttachmentInputItem,
  deps: ComposerIngestionDeps,
): Promise<IngestionFeedbackResult> => {
  if (item.kind === "directory") return deps.ingestImages([item]);
  const classification = await classifyAttachmentKind(item.file);
  switch (classification.kind) {
    case "image":
      return deps.imageAttachDisabled
        ? { accepted: [], rejected: [{ item, reason: "model_unsupported" }] }
        : deps.ingestImages([item]);
    case "audio":
      return deps.audioAttachDisabled
        ? { accepted: [], rejected: [{ item, reason: "model_unsupported" }] }
        : deps.ingestAudios([item]);
    case "text":
      return deps.ingestTextFiles([item]);
    case "unsupported":
      return { accepted: [], rejected: [{ item, reason: "unsupported_type" }] };
    default:
      classification satisfies never;
      throw new Error("Unsupported attachment classification");
  }
};

export const canAddExistingMedia = ({
  attachment,
  imageAttachDisabled,
  audioAttachDisabled,
  attachments,
}: {
  attachment: ExistingMediaAttachment;
  imageAttachDisabled: boolean;
  audioAttachDisabled: boolean;
  attachments: readonly ComposerAttachment[];
}): boolean => {
  const current = getComposerAttachmentAdmissionState(attachments);
  return (
    getExistingMediaAdmissionReason({
      attachment,
      ...current,
      imageAttachDisabled,
      audioAttachDisabled,
    }) === null
  );
};

export const buildOrderedComposerPart = (
  attachment: ComposerAttachment,
  imageByAsset: Map<MediaAssetId, LocalImagePartWithRepresentations>,
  audioByAsset: Map<MediaAssetId, LocalInputAudioPartWithRepresentations>,
  textParts: TextAttachmentPart[],
  textFiles: AttachedTextFile[],
): RenderableAttachmentPart[] => {
  if (attachment.kind === "existing") return [mediaItemToPart(attachment.item)];
  if (attachment.kind === "image") {
    const part = attachment.item.pendingKey ? imageByAsset.get(attachment.item.pendingKey) : undefined;
    return part ? [part] : [];
  }
  if (attachment.kind === "audio") {
    const part = attachment.item.pendingKey ? audioByAsset.get(attachment.item.pendingKey) : undefined;
    return part ? [part] : [];
  }
  const textIndex = textFiles.findIndex((file) => file.clientId === attachment.clientId);
  const part = textIndex >= 0 ? textParts[textIndex] : undefined;
  return part ? [part] : [];
};

export const getComposerAttachmentLimitState = (counts: { imageCount: number }): { isAtImageLimit: boolean } => {
  const isAtImageLimit = counts.imageCount >= IMAGE_MAX_PER_MESSAGE;
  return { isAtImageLimit };
};

export const textAttachmentLimits = (messageMaxBytes: ByteSize | undefined) => ({
  messageMaxBytes: messageMaxBytes ?? USER_SETTING_DEFAULTS.message_text_max_bytes,
});
