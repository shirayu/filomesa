import { CHAT_EXPORT_FILENAME_CONTRACT, type ChatExportFilenameContract } from "@/types/api/contracts.gen";

const precisionPartCount = {
  [CHAT_EXPORT_FILENAME_CONTRACT.precision]: 3,
} as const satisfies Record<ChatExportFilenameContract["precision"], number>;

const padUtcPart = (value: number): string => String(value).padStart(2, "0");

export const buildChatZipFilename = (date: Date = new Date()): string => {
  const dateParts = [String(date.getUTCFullYear()), padUtcPart(date.getUTCMonth() + 1), padUtcPart(date.getUTCDate())];
  const timeParts = [
    padUtcPart(date.getUTCHours()),
    padUtcPart(date.getUTCMinutes()),
    padUtcPart(date.getUTCSeconds()),
  ];
  const dateValue = dateParts.join(CHAT_EXPORT_FILENAME_CONTRACT.dateSeparator);
  const timeValue = timeParts
    .slice(0, precisionPartCount[CHAT_EXPORT_FILENAME_CONTRACT.precision])
    .join(CHAT_EXPORT_FILENAME_CONTRACT.timeSeparator);
  const timestamp = [dateValue, timeValue].join(CHAT_EXPORT_FILENAME_CONTRACT.dateTimeSeparator);
  return [CHAT_EXPORT_FILENAME_CONTRACT.prefix, timestamp, CHAT_EXPORT_FILENAME_CONTRACT.suffix].join("");
};
