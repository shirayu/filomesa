import type { SettingImportRegion } from "./regionMapping";

export const settingImportRegionLabel = (region: SettingImportRegion, t: (key: string) => string): string => {
  switch (region) {
    case "display":
      return t("userSettings.exportImport.import.regions.display");
    case "chat":
      return t("userSettings.exportImport.import.regions.chat");
    case "attachments":
      return t("userSettings.exportImport.import.regions.attachments");
    case "notifications":
      return t("userSettings.exportImport.import.regions.notifications");
    case "mediaCleanup":
      return t("userSettings.exportImport.import.regions.mediaCleanup");
    case "modelRuntime":
      return t("userSettings.exportImport.import.regions.modelRuntime");
    case "modelLibrary":
      return t("userSettings.exportImport.import.regions.modelLibrary");
  }
};
