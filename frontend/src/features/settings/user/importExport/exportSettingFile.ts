import { downloadBlob } from "@/lib/downloadFile";
import type { UserSettingExportResponse } from "@/types/api/types.gen";

const buildExportTimestamp = (): string =>
  [...new Date().toISOString()]
    .map((char) => (char === ":" || char === "." ? "-" : char))
    .join("")
    .slice(0, 19);

const buildSettingExportFilename = (timestamp: string): string => `user-setting-export-${timestamp}.json`;

export const downloadSettingExport = (envelope: UserSettingExportResponse): void => {
  downloadBlob(
    JSON.stringify(envelope, null, 2),
    buildSettingExportFilename(buildExportTimestamp()),
    "application/json",
  );
};
