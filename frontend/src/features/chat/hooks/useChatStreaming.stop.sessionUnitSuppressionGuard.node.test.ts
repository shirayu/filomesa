import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { z } from "zod";

/**
 * Independent guard for the Stop causal deduplication item: Stop
 * reconciliation deduplication must stay causal, carried by action, stream, and episode
 * identity. An earlier candidate design used session-unit sticky suppression shapes that
 * leaked past aborted finishes; those shapes must not re-enter the stop owner files. The
 * closed shape list and the scanned owner files live in the split's stop terminal inventory,
 * not in this test. The production Stop owner consumes the same inventory rows.
 */

const stopInventory = z
  .object({
    forbidden_session_unit_shapes: z.object({
      shapes: z.array(z.string()).min(1),
      scanned_owner_files: z.array(z.string()).min(1),
    }),
  })
  .parse(
    JSON.parse(
      readFileSync(resolve(process.cwd(), "tests/fixtures/cross_tab_event/stop-terminal-inventory.json"), "utf-8"),
    ),
  );

describe("stop suppression stays causal", () => {
  it("keeps every forbidden session-unit suppression shape out of the stop owner files", () => {
    for (const ownerFile of stopInventory.forbidden_session_unit_shapes.scanned_owner_files) {
      const source = readFileSync(resolve(process.cwd(), ownerFile), "utf-8");
      for (const shape of stopInventory.forbidden_session_unit_shapes.shapes) {
        expect(source, `${ownerFile} must not carry session-unit suppression shape ${shape}`).not.toContain(shape);
      }
    }
  });
});
