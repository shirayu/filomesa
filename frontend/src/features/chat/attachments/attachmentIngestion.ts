import {
  AUDIO_MAX_BYTES,
  AUDIO_MAX_PER_MESSAGE,
  AUDIO_MIME_TYPE,
  AUDIO_PROVIDER_FORMAT_BY_MIME,
  IMAGE_MAX_PER_MESSAGE,
  IMAGE_MIME_TYPE,
  IMAGE_TOTAL_MAX_BYTES,
} from "@/types/api/contracts.gen";
import { type ByteSize, parseByteSize } from "@/types/semantic-types.gen";
import { sumByteSizes } from "@/utils/byteSize";
import { decodeAsText } from "./textFileIngestion";

export type AttachmentInputItem = { kind: "file"; file: File } | { kind: "directory"; name: string };

/**
 * Discriminated result of classifying a dropped/selected file into an
 * ingestion pipeline. Callers must switch over `kind` with a `never` default
 * case: adding a new pipeline here without updating every switch is a
 * compile error, rather than the file silently falling through to the wrong
 * (or no) pipeline.
 */
export type AttachmentClassification =
  | { kind: "image" }
  | { kind: "audio" }
  | { kind: "text"; text: string }
  | { kind: "unsupported" };

export type AttachmentFileRejectionReason =
  | "directory"
  | "unsupported_type"
  | "unsupported_audio_format"
  | "model_unsupported"
  | "empty_file"
  | "invalid_filename"
  | "max_count"
  | "total_size_limit"
  | "file_size_limit"
  | "invalid_encoding";

export type DropUnavailableReason = "model_unsupported" | "upload_in_progress" | "saving" | "max_count";

export type DropAvailability = { enabled: true } | { enabled: false; reason: DropUnavailableReason };

export interface AttachmentRejection {
  item: AttachmentInputItem;
  reason: AttachmentFileRejectionReason;
}

export interface AttachmentIngestionResult<TAccepted = File> {
  accepted: TAccepted[];
  rejected: AttachmentRejection[];
}

type SupportedAudioMimeType = keyof typeof AUDIO_PROVIDER_FORMAT_BY_MIME;
type SupportedAudioFormat = (typeof AUDIO_PROVIDER_FORMAT_BY_MIME)[SupportedAudioMimeType];

export interface AcceptedAudioAttachment {
  file: File;
  mimeType: SupportedAudioMimeType;
  format: SupportedAudioFormat;
}

export interface AttachmentIngestionContext {
  currentCount: number;
  currentOriginalBytes: ByteSize;
}

const SUPPORTED_MIME_TYPES = new Set<string>(Object.values(IMAGE_MIME_TYPE));
const AUDIO_MIME_TYPES = new Set<string>(Object.values(AUDIO_MIME_TYPE));
const SUPPORTED_AUDIO_MIME_TYPES = new Set<string>(Object.keys(AUDIO_PROVIDER_FORMAT_BY_MIME));

const supportedAudioMetadata = (
  mimeType: string,
): { mimeType: SupportedAudioMimeType; format: SupportedAudioFormat } | null => {
  switch (mimeType) {
    case AUDIO_MIME_TYPE.WAV:
      return { mimeType, format: AUDIO_PROVIDER_FORMAT_BY_MIME["audio/wav"] };
    case AUDIO_MIME_TYPE.MPEG:
      return { mimeType, format: AUDIO_PROVIDER_FORMAT_BY_MIME["audio/mpeg"] };
    default:
      return null;
  }
};

export const filesToAttachmentItems = (files: FileList | readonly File[]): AttachmentInputItem[] =>
  Array.from(files, (file) => ({ kind: "file" as const, file }));

/**
 * Resolves the effective MIME type for an image candidate: sniffs magic bytes
 * via file-type first (catches extension-spoofed files that the browser's
 * `file.type` guess would otherwise trust), falling back to `file.type` when
 * file-type detects no known signature (e.g. corrupt/truncated input) so a
 * legitimate image is not rejected solely because sniffing was inconclusive.
 */
const resolveFileMimeType = async (file: File): Promise<string> => {
  // File signature detection is only needed when a user selects or drops an
  // attachment. Keep the relatively large detector out of the chat page
  // chunk until that interaction occurs.
  const { fileTypeFromBlob } = await import("file-type");
  const sniffed = await fileTypeFromBlob(file);
  return sniffed?.mime ?? file.type;
};

/**
 * Classifies a single file into an ingestion pipeline: image (by sniffed
 * magic bytes), else text (by successfully decoding as UTF-8 text), else
 * unsupported. Content-based rather than extension/MIME-allowlist-based,
 * since neither pipeline's actual acceptance check trusts those either.
 */
export const classifyAttachmentKind = async (file: File): Promise<AttachmentClassification> => {
  const mimeType = await resolveFileMimeType(file);
  if (SUPPORTED_MIME_TYPES.has(mimeType)) return { kind: "image" };
  if (AUDIO_MIME_TYPES.has(mimeType)) return { kind: "audio" };

  const text = await decodeAsText(file);
  if (text !== null) return { kind: "text", text };

  return { kind: "unsupported" };
};

const rejectionReason = (
  item: AttachmentInputItem,
  mimeType: string,
  count: number,
  totalBytes: ByteSize,
): AttachmentFileRejectionReason | null => {
  if (item.kind === "directory") return "directory";
  if (item.file.size === 0) return "empty_file";
  if (!SUPPORTED_MIME_TYPES.has(mimeType)) return "unsupported_type";
  if (count >= IMAGE_MAX_PER_MESSAGE) return "max_count";
  if (sumByteSizes([totalBytes, parseByteSize(item.file.size)]) > IMAGE_TOTAL_MAX_BYTES) return "total_size_limit";
  return null;
};

export const ingestAttachmentItems = async (
  items: readonly AttachmentInputItem[],
  context: AttachmentIngestionContext,
): Promise<AttachmentIngestionResult> => {
  const accepted: File[] = [];
  const rejected: AttachmentRejection[] = [];
  let count = context.currentCount;
  let totalBytes = context.currentOriginalBytes;

  for (const item of items) {
    const mimeType = item.kind === "file" ? await resolveFileMimeType(item.file) : "";
    const reason = rejectionReason(item, mimeType, count, totalBytes);

    if (reason) {
      rejected.push({ item, reason });
      continue;
    }

    const file = item.kind === "file" ? item.file : null;
    if (!file) continue;
    accepted.push(file);
    count += 1;
    totalBytes = sumByteSizes([totalBytes, parseByteSize(file.size)]);
  }

  return { accepted, rejected };
};

export interface AttachmentSplitResult {
  imageItems: AttachmentInputItem[];
  audioItems: AttachmentInputItem[];
  textItems: AttachmentInputItem[];
  unsupported: AttachmentRejection[];
}

export interface AttachmentKindAvailability {
  imageEnabled?: boolean;
  audioEnabled?: boolean;
}

/**
 * Routes items to the image/text ingestion pipelines via classifyAttachmentKind.
 * Directories are routed to the image pipeline unchanged so its existing
 * `directory` rejection reason continues to produce the right feedback.
 */
export const splitAttachmentItemsByKind = async (
  items: readonly AttachmentInputItem[],
  availability: AttachmentKindAvailability = {},
): Promise<AttachmentSplitResult> => {
  const imageItems: AttachmentInputItem[] = [];
  const audioItems: AttachmentInputItem[] = [];
  const textItems: AttachmentInputItem[] = [];
  const unsupported: AttachmentRejection[] = [];
  const imageEnabled = availability.imageEnabled ?? true;
  const audioEnabled = availability.audioEnabled ?? true;

  for (const item of items) {
    if (item.kind === "directory") {
      imageItems.push(item);
      continue;
    }
    const classification = await classifyAttachmentKind(item.file);
    switch (classification.kind) {
      case "image":
        if (imageEnabled) imageItems.push(item);
        else unsupported.push({ item, reason: "model_unsupported" });
        break;
      case "audio":
        if (audioEnabled) audioItems.push(item);
        else unsupported.push({ item, reason: "model_unsupported" });
        break;
      case "text":
        textItems.push(item);
        break;
      case "unsupported":
        unsupported.push({ item, reason: "unsupported_type" });
        break;
      default:
        classification satisfies never;
    }
  }

  return { imageItems, audioItems, textItems, unsupported };
};

const audioRejectionReason = (
  item: AttachmentInputItem,
  mimeType: string,
  count: number,
): AttachmentFileRejectionReason | null => {
  if (item.kind === "directory") return "directory";
  if (item.file.size === 0) return "empty_file";
  if (!AUDIO_MIME_TYPES.has(mimeType)) return "unsupported_type";
  if (!SUPPORTED_AUDIO_MIME_TYPES.has(mimeType)) return "unsupported_audio_format";
  if (count >= AUDIO_MAX_PER_MESSAGE) return "max_count";
  if (parseByteSize(item.file.size) > AUDIO_MAX_BYTES) return "file_size_limit";
  return null;
};

export const ingestAudioAttachmentItems = async (
  items: readonly AttachmentInputItem[],
  context: AttachmentIngestionContext,
): Promise<AttachmentIngestionResult<AcceptedAudioAttachment>> => {
  const accepted: AcceptedAudioAttachment[] = [];
  const rejected: AttachmentRejection[] = [];
  let count = context.currentCount;

  for (const item of items) {
    const mimeType = item.kind === "file" ? await resolveFileMimeType(item.file) : "";
    const reason = audioRejectionReason(item, mimeType, count);
    if (reason) {
      rejected.push({ item, reason });
      continue;
    }

    const file = item.kind === "file" ? item.file : null;
    if (!file) continue;
    const metadata = supportedAudioMetadata(mimeType);
    if (!metadata) {
      rejected.push({ item, reason: "unsupported_audio_format" });
      continue;
    }
    accepted.push({
      file,
      ...metadata,
    });
    count += 1;
  }

  return { accepted, rejected };
};

export const resolveDropAvailability = (
  candidates: readonly { unavailable: boolean; reason: DropUnavailableReason }[],
): DropAvailability => {
  const match = candidates.find((candidate) => candidate.unavailable);
  return match ? { enabled: false, reason: match.reason } : { enabled: true };
};
