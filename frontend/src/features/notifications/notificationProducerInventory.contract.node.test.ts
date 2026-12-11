import { globSync, readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

interface ProductionSource {
  id: string;
  path: string;
  markers: string[];
}

interface CallbackSource {
  path: string;
  markers: string[];
}

interface ProducerInventory {
  version: number;
  inventory_id: string;
  production_sources: ProductionSource[];
  direct_notification_sources: string[];
  non_notification_callbacks: CallbackSource[];
}

const fixturePath = path.resolve(process.cwd(), "tests/fixtures/notifications/producer-inventory.json");

const isRecord = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === "object" && !Array.isArray(value);

const isStringArray = (value: unknown): value is string[] =>
  Array.isArray(value) && value.every((item) => typeof item === "string");

const isProductionSource = (value: unknown): value is ProductionSource =>
  isRecord(value) && typeof value.id === "string" && typeof value.path === "string" && isStringArray(value.markers);

const isCallbackSource = (value: unknown): value is CallbackSource =>
  isRecord(value) && typeof value.path === "string" && isStringArray(value.markers);

const parseInventory = (value: unknown): ProducerInventory => {
  if (!isRecord(value)) throw new Error("notification producer inventory must be an object");
  if (
    typeof value.version !== "number" ||
    typeof value.inventory_id !== "string" ||
    !Array.isArray(value.production_sources) ||
    !value.production_sources.every(isProductionSource) ||
    !isStringArray(value.direct_notification_sources) ||
    !Array.isArray(value.non_notification_callbacks) ||
    !value.non_notification_callbacks.every(isCallbackSource)
  ) {
    throw new Error("notification producer inventory has an invalid shape");
  }
  return {
    version: value.version,
    inventory_id: value.inventory_id,
    production_sources: value.production_sources,
    direct_notification_sources: value.direct_notification_sources,
    non_notification_callbacks: value.non_notification_callbacks,
  };
};

const inventory = parseInventory(JSON.parse(readFileSync(fixturePath, "utf-8")));

const readSource = (relativePath: string): string => readFileSync(path.resolve(process.cwd(), relativePath), "utf-8");

const productionSourcePaths = (): string[] =>
  globSync("frontend/src/features/chat/**/*.{ts,tsx}", { cwd: process.cwd() })
    .concat(globSync("frontend/src/hooks/api/**/*.{ts,tsx}", { cwd: process.cwd() }))
    .filter((file) => !file.includes(".test."))
    .filter((file) => {
      const source = readSource(file);
      return (
        /from ["']@\/(?:hooks\/useNotifications|features\/notifications\/NotificationProvider)["']/.test(source) &&
        /\b(?:notify|notifyError|reportOperationFailure)\s*\(/.test(source)
      );
    })
    .sort();

describe("chat notification producer inventory", () => {
  it("keeps every independent producer row connected to live source markers", () => {
    expect(inventory).toMatchObject({ version: 1, inventory_id: "chat-notification-producers" });
    expect(new Set(inventory.production_sources.map((source) => source.id)).size).toBe(
      inventory.production_sources.length,
    );

    for (const producer of inventory.production_sources) {
      const source = readSource(producer.path);
      for (const marker of producer.markers) {
        expect(source, `${producer.id} must retain marker ${marker}`).toContain(marker);
      }
    }
  });

  it("keeps the direct notification caller set closed", () => {
    expect(productionSourcePaths()).toEqual([...inventory.direct_notification_sources].sort());
  });

  it("keeps non-notification callbacks explicitly classified", () => {
    for (const callback of inventory.non_notification_callbacks) {
      const source = readSource(callback.path);
      for (const marker of callback.markers) {
        expect(source, `${callback.path} must retain marker ${marker}`).toContain(marker);
      }
      expect(source).not.toContain("useNotificationActions");
    }
  });
});
