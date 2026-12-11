import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

const publicDirectory = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../public");

describe("og.png", () => {
  it("is a 1200x630 PNG", () => {
    const header = fs.readFileSync(path.join(publicDirectory, "og.png")).subarray(0, 24);
    expect(header.subarray(1, 4).toString("ascii")).toBe("PNG");
    expect(header.readUInt32BE(16)).toBe(1200);
    expect(header.readUInt32BE(20)).toBe(630);
  });
});
