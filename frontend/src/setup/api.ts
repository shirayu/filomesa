import { createClient, createConfig } from "@/types/setup-api/client";

export const setupApiClient = createClient(
  createConfig({
    baseUrl: typeof window === "undefined" ? "" : window.location.origin,
    credentials: "same-origin",
    throwOnError: true,
  }),
);
