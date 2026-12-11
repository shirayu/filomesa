import type { TextAttachmentPart } from "@/types/api/types.gen";
import type { Message, RenderableImagePart, RenderableInputAudioPart } from "@/types/chat";
import type { ClientAttachmentId } from "@/types/local-ids";
import type {
  EditAttachmentKey,
  EditAttachmentOrderEntry,
  EditAttachmentOrderKind,
  EditOrderedAttachment,
} from "./contracts";
import { getAudioPartIdentity, getImagePartIdentity, getTextAttachmentPartIdentity } from "./editDraft";

type EditablePart = RenderableImagePart | RenderableInputAudioPart | TextAttachmentPart;

const isEditableEditPart = (part: Message["parts"][number]): part is EditablePart =>
  (part.type === "image" && "media_asset_id" in part && "media_type" in part) ||
  (part.type === "input_audio" && "media_asset_id" in part && "media_type" in part) ||
  (part.type === "text_attachment" && "filename" in part && "text" in part);

const kindForPart = (part: EditablePart): EditAttachmentOrderKind => {
  if (part.type === "image") return "image";
  if (part.type === "input_audio") return "audio";
  return "text";
};

const mapSourcePartsByKey = (sourceParts: readonly EditablePart[]): Map<EditAttachmentKey, EditablePart> => {
  const sourceByKey = new Map<EditAttachmentKey, EditablePart>();
  for (const part of sourceParts) {
    const key = sourceEditAttachmentKey(part);
    if (sourceByKey.has(key)) throw new Error("EDIT_ATTACHMENT_ORDER_DUPLICATE_SOURCE");
    sourceByKey.set(key, part);
  }
  return sourceByKey;
};

const resolveOrderedEntry = (
  entry: EditAttachmentOrderEntry,
  sourceByKey: ReadonlyMap<EditAttachmentKey, EditablePart>,
  additionsByKey: ReadonlyMap<EditAttachmentKey, EditablePart>,
  used: Set<EditAttachmentKey>,
): EditOrderedAttachment => {
  if (used.has(entry.key)) throw new Error("EDIT_ATTACHMENT_ORDER_DUPLICATE");
  const part = entry.key.startsWith("source:") ? sourceByKey.get(entry.key) : additionsByKey.get(entry.key);
  if (!part) throw new Error("EDIT_ATTACHMENT_ORDER_UNKNOWN_KEY");
  if (kindForPart(part) !== entry.kind) throw new Error("EDIT_ATTACHMENT_ORDER_KIND_MISMATCH");
  used.add(entry.key);
  return { ...entry, part };
};

export const createSourceEditOrderedAttachments = (message: Message): EditOrderedAttachment[] =>
  message.parts.flatMap((part) => {
    if (!isEditableEditPart(part)) return [];
    return [{ key: sourceEditAttachmentKey(part), kind: kindForPart(part), part }];
  });

export const resolveEditAttachmentOrder = (
  entries: readonly EditAttachmentOrderEntry[],
  sourceParts: readonly EditablePart[],
  additionsByKey: ReadonlyMap<EditAttachmentKey, EditablePart>,
): EditOrderedAttachment[] => {
  const sourceByKey = mapSourcePartsByKey(sourceParts);
  const candidates = new Map<EditAttachmentKey, EditablePart>(sourceByKey);
  for (const [key, part] of additionsByKey) {
    if (candidates.has(key)) throw new Error("EDIT_ATTACHMENT_ORDER_DUPLICATE");
    candidates.set(key, part);
  }
  const used = new Set<EditAttachmentKey>();
  const resolved = entries.map((entry) => resolveOrderedEntry(entry, sourceByKey, additionsByKey, used));
  if (used.size !== candidates.size) throw new Error("EDIT_ATTACHMENT_ORDER_UNPLACED_PART");
  return resolved;
};

export const sourceEditAttachmentKey = (part: EditablePart): EditAttachmentKey => {
  if (part.type === "image") return `source:image:${getImagePartIdentity(part)}`;
  if (part.type === "input_audio") return `source:audio:${getAudioPartIdentity(part)}`;
  return `source:text:${getTextAttachmentPartIdentity(part)}`;
};

export const pendingEditAttachmentKey = (
  kind: EditAttachmentOrderKind,
  clientId: ClientAttachmentId,
): EditAttachmentKey => `pending:${kind}:${clientId}`;

export const libraryEditAttachmentKey = (
  kind: Extract<EditAttachmentOrderKind, "image" | "audio">,
  clientId: ClientAttachmentId,
): EditAttachmentKey => `library:${kind}:${clientId}`;

export const createSourceEditAttachmentOrder = (message: Message): EditAttachmentOrderEntry[] =>
  createSourceEditOrderedAttachments(message).map(({ key, kind }) => ({ key, kind }));

export const reorderEditAttachmentOrder = (
  entries: readonly EditAttachmentOrderEntry[],
  fromIndex: number,
  toIndex: number,
): EditAttachmentOrderEntry[] => {
  if (fromIndex === toIndex || fromIndex < 0 || toIndex < 0 || fromIndex >= entries.length || toIndex >= entries.length)
    return [...entries];
  const next = [...entries];
  const [moved] = next.splice(fromIndex, 1);
  if (moved) next.splice(toIndex, 0, moved);
  return next;
};

export const removeEditAttachmentOrderKey = (
  entries: readonly EditAttachmentOrderEntry[],
  key: EditAttachmentKey,
): EditAttachmentOrderEntry[] => entries.filter((entry) => entry.key !== key);

export const replaceEditAttachmentOrderKey = (
  entries: readonly EditAttachmentOrderEntry[],
  previousKey: EditAttachmentKey,
  nextKey: EditAttachmentKey,
): EditAttachmentOrderEntry[] =>
  entries.map((entry) => (entry.key === previousKey ? { ...entry, key: nextKey } : entry));

export const appendEditAttachmentOrder = (
  entries: readonly EditAttachmentOrderEntry[],
  additions: readonly EditAttachmentOrderEntry[],
): EditAttachmentOrderEntry[] => [
  ...entries,
  ...additions.filter((addition) => !entries.some((entry) => entry.key === addition.key)),
];
