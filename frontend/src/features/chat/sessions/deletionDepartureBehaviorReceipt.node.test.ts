import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { z } from "zod";

const surfaceResultSchema = z.enum(["effect", "non-effect"]);
const receiptRowSchema = z.object({
  row_id: z.string(),
  caller_sequence_id: z.string(),
  required_command_port: z.string(),
  session_identity_provenance: z.string(),
  reason_provenance: z.string(),
  surface_results: z.record(z.string(), surfaceResultSchema),
  duplicate_result: surfaceResultSchema,
  other_session_result: surfaceResultSchema,
});
const failureRowSchema = z.object({
  row_id: z.string(),
  caller_sequence_id: z.string(),
  required_command_port: z.string(),
  session_identity_provenance: z.string(),
  reason_provenance: z.string(),
  command_result: z.literal("not-invoked"),
  non_effect_surfaces: z.record(z.string(), z.literal("non-effect")),
});
const receiptSchema = z.object({
  schema_version: z.string(),
  receipt_id: z.string(),
  inventory_id: z.string(),
  closed_reason: z.string(),
  command_port: z.string(),
  rows: z.array(receiptRowSchema),
  failure_rows: z.array(failureRowSchema),
});
const inventoryRowSchema = z.object({
  row_id: z.string(),
  required_command_port: z.string(),
  side_effect_surfaces: z.array(z.string()),
  duplicate_non_effect: z.boolean(),
  other_session_non_effect: z.boolean(),
});
const inventorySchema = z.object({
  inventory_id: z.string(),
  closed_reason: z.string(),
  rows: z.array(inventoryRowSchema),
  failure_rows: z.array(z.object({ row_id: z.string(), non_effect_surfaces: z.array(z.string()) })),
});

const readJson = (path: string): unknown => JSON.parse(readFileSync(resolve(process.cwd(), path), "utf-8"));

describe("deletion departure production behavior receipt", () => {
  it("covers the independently reviewed caller and failure row sets", () => {
    const inventory = inventorySchema.parse(readJson("tests/fixtures/cross_tab_event/deletion-caller-inventory.json"));
    const receipt = receiptSchema.parse(
      readJson("tests/fixtures/cross_tab_event/deletion-caller-behavior-receipt.json"),
    );

    expect(receipt.schema_version).toBe("1");
    expect(receipt.inventory_id).toBe(inventory.inventory_id);
    expect(receipt.closed_reason).toBe(inventory.closed_reason);
    expect(receipt.command_port).toBe("createSessionDepartureCommand");
    expect(new Set(receipt.rows.map((row) => row.row_id))).toEqual(new Set(inventory.rows.map((row) => row.row_id)));
    expect(new Set(receipt.failure_rows.map((row) => row.row_id))).toEqual(
      new Set(inventory.failure_rows.map((row) => row.row_id)),
    );

    for (const inventoryRow of inventory.rows) {
      const receiptRow = receipt.rows.find((row) => row.row_id === inventoryRow.row_id);
      expect(receiptRow).toBeDefined();
      expect(receiptRow?.required_command_port).toBe(inventoryRow.required_command_port);
      expect(Object.keys(receiptRow?.surface_results ?? {}).sort()).toEqual(
        [...inventoryRow.side_effect_surfaces].sort(),
      );
      expect(Object.values(receiptRow?.surface_results ?? {}).every((result) => result === "effect")).toBe(true);
      if (inventoryRow.duplicate_non_effect) {
        expect(receiptRow?.duplicate_result).toBe("non-effect");
      }
      if (inventoryRow.other_session_non_effect) {
        expect(receiptRow?.other_session_result).toBe("non-effect");
      }
      expect(receiptRow?.caller_sequence_id).toMatch(/^production\./);
      expect(receiptRow?.session_identity_provenance).not.toHaveLength(0);
      expect(receiptRow?.reason_provenance).toContain("session-gone");
    }

    for (const inventoryRow of inventory.failure_rows) {
      const receiptRow = receipt.failure_rows.find((row) => row.row_id === inventoryRow.row_id);
      expect(receiptRow).toBeDefined();
      expect(receiptRow?.command_result).toBe("not-invoked");
      expect(Object.keys(receiptRow?.non_effect_surfaces ?? {}).sort()).toEqual(
        [...inventoryRow.non_effect_surfaces].sort(),
      );
      expect(Object.values(receiptRow?.non_effect_surfaces ?? {}).every((result) => result === "non-effect")).toBe(
        true,
      );
    }
  });
});
