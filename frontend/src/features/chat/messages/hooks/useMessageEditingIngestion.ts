import {
  type AttachmentIngestionResult,
  type AttachmentInputItem,
  splitAttachmentItemsByKind,
} from "@/features/chat/attachments/attachmentIngestion";

export type EditIngest = (items: readonly AttachmentInputItem[]) => Promise<{ accepted: readonly unknown[] }>;

const ingestOneEditItem = async (
  item: AttachmentInputItem,
  ingestImage: EditIngest,
  ingestAudio: EditIngest,
  ingestText: EditIngest,
  reportIngestion: (result: AttachmentIngestionResult) => void,
) => {
  const { imageItems, audioItems, textItems, unsupported } = await splitAttachmentItemsByKind([item]);
  if (imageItems.length > 0) await ingestImage(imageItems);
  if (audioItems.length > 0) await ingestAudio(audioItems);
  if (textItems.length > 0) await ingestText(textItems);
  if (unsupported.length > 0) reportIngestion({ accepted: [], rejected: unsupported });
};

export const ingestEditItemsInOrder = async (
  items: readonly AttachmentInputItem[],
  ingestImage: EditIngest,
  ingestAudio: EditIngest,
  ingestText: EditIngest,
  reportIngestion: (result: AttachmentIngestionResult) => void,
) => {
  for (const item of items) await ingestOneEditItem(item, ingestImage, ingestAudio, ingestText, reportIngestion);
};
