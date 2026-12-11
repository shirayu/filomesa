import fs from "node:fs";
import path from "node:path";
import { runCheck } from "./check-semantic-types-frontend";
import { setupTestRoot, teardownTestRoot } from "./test-helpers";

describe("semantic identifier frontend scanner: duration and byte fixtures", () => {
  let root: string;

  beforeEach(() => {
    root = setupTestRoot();
  });

  afterEach(() => {
    teardownTestRoot(root);
  });

  it("enforces duration millisecond and auth session generation frontend-only families", () => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        "const duration_ms: number = 100;",
        "const generatedDurationMs: number = 200;",
        "const authSessionGeneration: number = 1;",
        "void duration_ms;",
        "void generatedDurationMs;",
        "void authSessionGeneration;",
      ].join("\n"),
    );

    expect(runCheck(root).map((issue) => issue.message)).toEqual([
      'SEMTYP002: "duration_ms" must use DurationMilliseconds, found number',
      'SEMTYP002: "generatedDurationMs" must use DurationMilliseconds, found number',
      'SEMTYP002: "authSessionGeneration" must use AuthSessionGeneration, found number',
    ]);
  });

  it("accepts generated duration and auth generation frontend brands", () => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        "declare const brand: unique symbol;",
        "type DurationMilliseconds = number & { readonly [brand]: 'DurationMilliseconds' };",
        "type AuthSessionGeneration = number & { readonly [brand]: 'AuthSessionGeneration' };",
        "declare function trustedDurationMilliseconds(value: number): DurationMilliseconds;",
        "declare function trustedAuthSessionGeneration(value: number): AuthSessionGeneration;",
        "const duration_ms: DurationMilliseconds = trustedDurationMilliseconds(100);",
        "const authSessionGeneration: AuthSessionGeneration = trustedAuthSessionGeneration(1);",
        "void duration_ms;",
        "void authSessionGeneration;",
      ].join("\n"),
    );

    expect(runCheck(root)).toEqual([]);
  });

  it("does not treat timestamps or generic generation counters as duration/auth semantic types", () => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        "const expiresAtMs: number = Date.now();",
        "const generation: number = 1;",
        "void expiresAtMs;",
        "void generation;",
      ].join("\n"),
    );

    expect(runCheck(root)).toEqual([]);
  });

  it("can detect TotalBytes through the ByteSize matcher without rejecting branded values", () => {
    const policyPath = path.join(root, "config/policy/semantic-types.json");
    const policy = JSON.parse(fs.readFileSync(policyPath, "utf8"));
    const byteSize = policy.identifiers.find((item: { category: string }) => item.category === "byte_size");
    byteSize.matchers.push(
      { kind: "suffix", value: "_total_bytes" },
      { kind: "suffix", value: "TotalBytes", require_longer_than: 10 },
    );
    fs.writeFileSync(policyPath, JSON.stringify(policy));

    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        "declare const brand: unique symbol;",
        "type ByteSize = number & { readonly [brand]: 'ByteSize' };",
        "declare function trustedByteSize(value: number): ByteSize;",
        "const currentTotalBytes: number = 100;",
        "const knownTotalBytes: ByteSize = trustedByteSize(200);",
        "void currentTotalBytes;",
        "void knownTotalBytes;",
      ].join("\n"),
    );

    expect(runCheck(root).map((issue) => issue.message)).toEqual([
      'SEMTYP002: "currentTotalBytes" must use ByteSize, found number',
    ]);
  });
});
