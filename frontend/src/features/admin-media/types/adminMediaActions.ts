import type { AdminMediaAssetItem, AdminMediaOrphanItem } from "@/types/api/types.gen";

export type AdminMediaConfirmAction =
  | { kind: "deleteAssets"; items: AdminMediaAssetItem[] }
  | { kind: "retryDeleting"; items: AdminMediaAssetItem[] }
  | { kind: "deleteOrphans"; items: AdminMediaOrphanItem[] }
  | { kind: "runScan" };
