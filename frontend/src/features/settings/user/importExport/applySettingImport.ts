import type { useSettingMutations } from "@/hooks/useSettingMutations";
import type { UserSettingExportResponse } from "@/types/api/types.gen";
import {
  SETTING_IMPORT_REGIONS,
  type SettingImportRegion,
  toAttachmentsSettingRequest,
  toChatSettingRequest,
  toDisplaySettingRequest,
  toMediaCleanupSettingRequest,
  toModelRuntimeSettingRequest,
  toModelUserMetadataRequest,
  toNotificationsSettingRequest,
} from "./regionMapping";

export type SettingImportRegionResult =
  | { region: SettingImportRegion; status: "success" }
  | { region: SettingImportRegion; status: "failure"; error: unknown };

export type SettingImportSummary = {
  results: SettingImportRegionResult[];
  succeededRegions: SettingImportRegion[];
  failedRegions: SettingImportRegion[];
};

type SettingMutations = ReturnType<typeof useSettingMutations>;

const REGION_APPLIERS: Record<
  SettingImportRegion,
  (envelope: UserSettingExportResponse, mutations: SettingMutations) => Promise<unknown>
> = {
  display: (envelope, mutations) => mutations.updateDisplaySetting(toDisplaySettingRequest(envelope)),
  chat: (envelope, mutations) => mutations.updateChatSetting(toChatSettingRequest(envelope)),
  attachments: (envelope, mutations) => mutations.updateAttachmentsSetting(toAttachmentsSettingRequest(envelope)),
  notifications: (envelope, mutations) => mutations.updateNotificationsSetting(toNotificationsSettingRequest(envelope)),
  mediaCleanup: (envelope, mutations) => mutations.updateMediaCleanupSetting(toMediaCleanupSettingRequest(envelope)),
  modelRuntime: (envelope, mutations) => mutations.updateModelRuntimeSetting(toModelRuntimeSettingRequest(envelope)),
  modelLibrary: (envelope, mutations) => mutations.updateModelUserMetadata(toModelUserMetadataRequest(envelope)),
};

/**
 * Applies the imported envelope to each region-scoped PUT in sequence. Regions are independent
 * PUTs, so a failure in one region must not block the others from being attempted; the caller
 * must not roll back regions that succeeded or silently reset them to defaults, and must surface
 * which regions succeeded and which failed.
 */
export const applySettingImport = async (
  envelope: UserSettingExportResponse,
  mutations: SettingMutations,
): Promise<SettingImportSummary> => {
  const results: SettingImportRegionResult[] = [];

  for (const region of SETTING_IMPORT_REGIONS) {
    try {
      await REGION_APPLIERS[region](envelope, mutations);
      results.push({ region, status: "success" });
    } catch (error) {
      results.push({ region, status: "failure", error });
    }
  }

  return {
    results,
    succeededRegions: results.filter((result) => result.status === "success").map((result) => result.region),
    failedRegions: results.filter((result) => result.status === "failure").map((result) => result.region),
  };
};
