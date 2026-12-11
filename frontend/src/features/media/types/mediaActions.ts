import type { MediaResponseItem } from "@/types/api/types.gen";

export type MediaConfirmAction =
  | { kind: "deleteItem"; item: MediaResponseItem }
  | { kind: "deletePending"; item: MediaResponseItem }
  | { kind: "cleanupUnused"; count: number }
  | { kind: "cleanupPending"; count: number };
