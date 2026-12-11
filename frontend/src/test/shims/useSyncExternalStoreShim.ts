import { createRequire } from "node:module";

type ShimModule = {
  useSyncExternalStore: typeof import("react").useSyncExternalStore;
};

const require = createRequire(import.meta.url);
const shimModule: ShimModule = require("use-sync-external-store/shim");

export const useSyncExternalStore = shimModule.useSyncExternalStore;
