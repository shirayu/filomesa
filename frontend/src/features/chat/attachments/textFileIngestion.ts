import { v7 as uuidv7 } from "uuid";
import type { TextAttachmentPart } from "@/types/api/types.gen";
import type { ClientAttachmentId } from "@/types/local-ids";
import {
  type ByteSize,
  parseByteSize,
  parsePartId,
  type TextAttachmentFilename,
  type TextAttachmentIdentity,
  trustedTextAttachmentFilename,
} from "@/types/semantic-types.gen";
import { sumByteSizes } from "@/utils/byteSize";
import type { AttachmentFileRejectionReason, AttachmentInputItem, AttachmentRejection } from "./attachmentIngestion";

const REPLACEMENT_CHAR = "\uFFFD";
const MAX_REPLACEMENT_CHAR_RATIO = 0.01;
const MAX_TEXT_ATTACHMENT_FILENAME_BYTES = 255;
export const PASTED_TEXT_ATTACHMENT_FILENAME = "pasted-text.txt";

export interface TextAttachmentLimits {
  messageMaxBytes: ByteSize;
}

export interface AttachedTextFile {
  clientId: ClientAttachmentId;
  name: TextAttachmentFilename;
  sizeBytes: ByteSize;
  text: string;
}

export interface TextAttachmentIngestionResult {
  accepted: AttachedTextFile[];
  rejected: AttachmentRejection[];
}

export interface TextAttachmentIngestionContext {
  currentTotalBytes: ByteSize;
}

const replacementCharRatio = (text: string): number => {
  if (text.length === 0) return 0;
  let replacementCount = 0;
  for (const char of text) {
    if (char === REPLACEMENT_CHAR) replacementCount += 1;
  }
  return replacementCount / text.length;
};

/** Unicode category Cc (control characters) spans exactly U+0000-U+001F and U+007F-U+009F. */
const isControlCodePoint = (codePoint: number): boolean =>
  (codePoint >= 0x00 && codePoint <= 0x1f) || (codePoint >= 0x7f && codePoint <= 0x9f);

const hasControlCharacter = (value: string): boolean => {
  for (const char of value) {
    const codePoint = char.codePointAt(0);
    if (codePoint !== undefined && isControlCodePoint(codePoint)) return true;
  }
  return false;
};

/**
 * Decodes a file as UTF-8 text, returning null if too much of the decoded
 * content is the U+FFFD replacement character (i.e. it looks like binary).
 * This is a content-based check (no extension/MIME allowlist): whether a file
 * counts as "text" is decided by whether it decodes cleanly, not by its name
 * or the browser-guessed MIME type (unreliable across browsers/OSes for
 * extensions like .md).
 */
export const decodeAsText = async (file: File): Promise<string | null> => {
  const text = await file.text();
  return replacementCharRatio(text) > MAX_REPLACEMENT_CHAR_RATIO ? null : text;
};

const rejectionReason = (item: AttachmentInputItem): AttachmentFileRejectionReason | null => {
  if (item.kind === "directory") return "directory";
  if (item.file.size === 0) return "empty_file";
  return null;
};

/**
 * Rejection reasons for editing the text of an already-attached file
 * (composer draft or retained message attachment). A strict subset of
 * AttachmentFileRejectionReason: editing never encounters "directory",
 * "unsupported_type", or "invalid_encoding", and adds "empty_text" for the
 * edit-specific rule that clearing the content is not an implicit delete,
 * plus "empty_filename" for the same rule applied to the filename field.
 */
export type TextAttachmentEditRejectionReason =
  | "empty_text"
  | "empty_filename"
  | "invalid_filename"
  | "total_size_limit"
  | "attachment_not_found";

/**
 * On success, callers receive the identity (see getTextAttachmentPartIdentity)
 * that now refers to the saved element. For id-based parts this is unchanged;
 * for id-less parts whose identity falls back to `filename:${filename}`, a
 * filename change shifts the identity, so a caller holding a stale identity
 * across a second save in the same UI session (e.g. an editor sheet that
 * stays open) must use the returned value rather than the one it closed over.
 */
export type SaveResult<
  TIdentity extends ClientAttachmentId | TextAttachmentIdentity = ClientAttachmentId | TextAttachmentIdentity,
> = { ok: true; identity: TIdentity } | { ok: false; reason: TextAttachmentEditRejectionReason };

/**
 * Validates an edited text attachment body against the message-wide
 * limits new ingestion uses, plus the edit-specific empty-text rule.
 * Returns only pass/fail (not a SaveResult), since the identity is only
 * knowable by the caller that owns the target element.
 */
export const validateEditedText = (
  text: string,
  context: { otherFilesTotalBytes: ByteSize },
  limits: TextAttachmentLimits,
): { ok: true } | { ok: false; reason: TextAttachmentEditRejectionReason } => {
  if (text.trim().length === 0) return { ok: false, reason: "empty_text" };

  const newSizeBytes = parseByteSize(new Blob([text]).size);
  if (sumByteSizes([context.otherFilesTotalBytes, newSizeBytes]) > limits.messageMaxBytes) {
    return { ok: false, reason: "total_size_limit" };
  }
  return { ok: true };
};

export const parseEditableTextAttachmentFilename = (
  filename: string,
): { ok: true; filename: TextAttachmentFilename } | { ok: false; reason: TextAttachmentEditRejectionReason } => {
  const normalized = filename.normalize("NFC");
  if (normalized.trim().length === 0) return { ok: false, reason: "empty_filename" };
  if (
    normalized === "." ||
    normalized === ".." ||
    normalized.includes("/") ||
    normalized.includes("\\") ||
    new Blob([normalized]).size > MAX_TEXT_ATTACHMENT_FILENAME_BYTES ||
    hasControlCharacter(normalized)
  ) {
    return { ok: false, reason: "invalid_filename" };
  }
  return { ok: true, filename: trustedTextAttachmentFilename(normalized) };
};

export const validateEditedFilename = (
  filename: string,
): { ok: true } | { ok: false; reason: TextAttachmentEditRejectionReason } => {
  const result = parseEditableTextAttachmentFilename(filename);
  return result.ok ? { ok: true } : result;
};

/**
 * Validates candidate text files (already classified as text by
 * classifyAttachmentKind) against the message text limit. Unlike image
 * ingestion, this performs the (synchronous, local) file read as part of
 * ingestion — there is no upload step, so "accepted" already carries the
 * decoded text content.
 */
export const ingestTextAttachmentItems = async (
  items: readonly AttachmentInputItem[],
  context: TextAttachmentIngestionContext,
  limits: TextAttachmentLimits,
  createClientId: () => ClientAttachmentId,
): Promise<TextAttachmentIngestionResult> => {
  const accepted: AttachedTextFile[] = [];
  const rejected: AttachmentRejection[] = [];
  let totalBytes = context.currentTotalBytes;

  for (const item of items) {
    const reason = rejectionReason(item);
    if (reason) {
      rejected.push({ item, reason });
      continue;
    }

    const file = item.kind === "file" ? item.file : null;
    if (!file) continue;

    const text = await decodeAsText(file);
    if (text === null) {
      rejected.push({ item, reason: "invalid_encoding" });
      continue;
    }

    const filenameResult = parseEditableTextAttachmentFilename(file.name);
    if (!filenameResult.ok) {
      rejected.push({ item, reason: "invalid_filename" });
      continue;
    }

    const sizeBytes = parseByteSize(new Blob([text]).size);
    if (sumByteSizes([totalBytes, sizeBytes]) > limits.messageMaxBytes) {
      rejected.push({ item, reason: "total_size_limit" });
      continue;
    }

    accepted.push({
      clientId: createClientId(),
      name: filenameResult.filename,
      sizeBytes,
      text,
    });
    totalBytes = sumByteSizes([totalBytes, sizeBytes]);
  }

  return { accepted, rejected };
};

export const ingestRawTextAttachment = (
  text: string,
  context: TextAttachmentIngestionContext,
  limits: TextAttachmentLimits,
  createClientId: () => ClientAttachmentId,
): TextAttachmentIngestionResult => {
  const size = new Blob([text]).size;
  const file = new File([text], PASTED_TEXT_ATTACHMENT_FILENAME, { type: "text/plain" });
  const item: AttachmentInputItem = { kind: "file", file };
  const reason = rejectionReason(item);
  if (reason) return { accepted: [], rejected: [{ item, reason }] };
  if (sumByteSizes([context.currentTotalBytes, parseByteSize(size)]) > limits.messageMaxBytes) {
    return { accepted: [], rejected: [{ item, reason: "total_size_limit" }] };
  }

  return {
    accepted: [
      {
        clientId: createClientId(),
        name: trustedTextAttachmentFilename(PASTED_TEXT_ATTACHMENT_FILENAME),
        sizeBytes: parseByteSize(size),
        text,
      },
    ],
    rejected: [],
  };
};

/**
 * Convert attached text files to TextAttachmentPart payloads.
 * Symmetric with useImageAttachment.buildImageParts(): unlike the retracted
 * body-embedding approach, attachment content stays a separate ContentPart
 * rather than being merged into the message text.
 */
export const buildTextAttachmentParts = (files: readonly AttachedTextFile[]): TextAttachmentPart[] =>
  files.map((file) => ({
    id: parsePartId(uuidv7()),
    type: "text_attachment" as const,
    filename: file.name,
    text: file.text,
  }));
