import fs from "node:fs";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-semantic-types-frontend";
import { setupTestRoot, teardownTestRoot } from "./test-helpers";

describe("semantic identifier frontend scanner: byte-size enforcement", () => {
  let root: string;

  beforeEach(() => {
    root = setupTestRoot();
  });

  afterEach(() => {
    teardownTestRoot(root);
  });

  it("checks registered byte-size names before excluded name tokens", () => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      ["type ModelDetailInfo = {", "  modelSizeBytes: number | null;", "};", "void ({} as ModelDetailInfo);"].join(
        "\n",
      ),
    );

    expect(runCheck(root).map((issue) => issue.message)).toEqual([
      'SEMTYP002: "modelSizeBytes" must use ByteSize, found number | null',
    ]);
  });

  it("does not treat zod schema builders as byte-size values", () => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        "declare const z: { number: () => { min: (value: number) => unknown } };",
        "const schema = {",
        "  modelSizeBytes: z.number().min(0),",
        "};",
        "void schema;",
      ].join("\n"),
    );

    expect(runCheck(root)).toEqual([]);
  });
});
