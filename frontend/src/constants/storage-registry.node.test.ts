import { describe, expect, it } from "vitest";
import { SERVICE_STORAGE_KEY_METADATA, SERVICE_STORAGE_KEYS, STORAGE_KEY_METADATA, STORAGE_KEYS } from "./cache";

describe("storage registry", () => {
  it("defines metadata for every public storage key", () => {
    expect(Object.keys(STORAGE_KEY_METADATA).sort()).toEqual(Object.values(STORAGE_KEYS).sort());
  });

  it("keeps service-owned private keys out of the public storage registry", () => {
    for (const privateKey of Object.values(SERVICE_STORAGE_KEYS)) {
      expect(Object.values(STORAGE_KEYS)).not.toContain(privateKey);
      expect(Object.keys(STORAGE_KEY_METADATA)).not.toContain(privateKey);
    }
  });

  it("defines the storage kind for every service-owned key", () => {
    expect(Object.keys(SERVICE_STORAGE_KEY_METADATA).sort()).toEqual(Object.values(SERVICE_STORAGE_KEYS).sort());
    expect(SERVICE_STORAGE_KEY_METADATA).toEqual({
      "app.crossTabEvent": { storage: "local" },
      "app.crossTabEvents.tabId": { storage: "session" },
      "auth.refreshLeaseLock": { storage: "local" },
    });
  });

  it("keeps logout behavior aligned with storage scope", () => {
    expect(STORAGE_KEY_METADATA[STORAGE_KEYS.SIDEBAR_COLLAPSED].scope).toBe("application-scoped");
    expect(STORAGE_KEY_METADATA[STORAGE_KEYS.WORKFLOW_PANEL_OPEN].scope).toBe("device-scoped");
    expect(Object.values(STORAGE_KEYS)).not.toContain("workflow_pinned");
    expect(STORAGE_KEY_METADATA[STORAGE_KEYS.COMPOSER_TEXT_DRAFT]).toMatchObject({
      scope: "user-scoped",
      logoutBehavior: "clear",
    });
  });

  it("registers the composer draft as silent user-scoped session state", () => {
    expect(STORAGE_KEY_METADATA[STORAGE_KEYS.COMPOSER_TEXT_DRAFT]).toEqual({
      area: "session",
      scope: "user-scoped",
      logoutBehavior: "clear",
      tabSyncBehavior: "silent",
    });
  });
});
