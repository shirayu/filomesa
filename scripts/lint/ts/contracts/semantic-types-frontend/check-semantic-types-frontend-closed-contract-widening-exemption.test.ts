import fs from "node:fs";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { CLOSED_CONTRACT_BOUNDARY_EXEMPTION } from "../closed-contract-widening/contracts.gen";
import { checkFrontendUsage, runCheck } from "./check-semantic-types-frontend";
import { setupTestRoot, teardownTestRoot } from "./test-helpers";

const TAG = CLOSED_CONTRACT_BOUNDARY_EXEMPTION;

const CONTRACT_SOURCE = [
  'export const SOURCE_CONTRACT = { A: "a", B: "b" } as const;',
  "export type SourceContract = (typeof SOURCE_CONTRACT)[keyof typeof SOURCE_CONTRACT];",
].join("\n");

const REASON = "legacy serialization boundary, tracked in TICKET-1";

const writeContractModule = (root: string): void => {
  fs.mkdirSync(path.join(root, "frontend/src/types/api"), { recursive: true });
  fs.writeFileSync(path.join(root, "frontend/src/types/api/contracts.gen.ts"), CONTRACT_SOURCE);
};

const writeCcwConfig = (root: string, config: unknown): void => {
  fs.mkdirSync(path.join(root, "config/policy"), { recursive: true });
  fs.writeFileSync(path.join(root, "config/policy/closed-contract-widening.json"), JSON.stringify(config));
};

const BASE_CONFIG = {
  schema_version: 1,
  diagnostic_codes: { CCW000: "closed contract widened to a raw primitive target" },
  boundaries: [] satisfies unknown[],
  exemption_reasons: { minimum_length: 12, forbidden_terms: ["todo", "temporary"] },
};

const widenedSource = (exemptionCommentLines: readonly string[]): string =>
  [
    'import type { SourceContract } from "./types/api/contracts.gen";',
    "declare const selected: SourceContract;",
    ...exemptionCommentLines,
    "const value: string = selected;",
    "void value;",
  ].join("\n");

describe("checkFrontendUsage: closed-contract-boundary-exempt directive grammar matrix", () => {
  let root: string;

  beforeEach(() => {
    root = setupTestRoot();
    writeContractModule(root);
    writeCcwConfig(root, BASE_CONFIG);
  });

  afterEach(() => {
    teardownTestRoot(root);
  });

  const writeSample = (lines: readonly string[]): void => {
    fs.writeFileSync(path.join(root, "frontend/src/sample.ts"), widenedSource(lines));
  };

  describe("positive: consumed as an exemption, no CCW000/CCW001", () => {
    it.each([
      ["zero whitespace after lint:", `// lint:${TAG} - ${REASON}`],
      ["one whitespace after lint:", `// lint: ${TAG} - ${REASON}`],
      ["two whitespace after lint:", `// lint:  ${TAG} - ${REASON}`],
    ])("%s", (_label, line) => {
      writeSample([line]);
      expect(checkFrontendUsage(root)).toEqual([]);
    });
  });

  describe("negative: directive not recognized, CCW000 still fires", () => {
    it.each([
      ["marker typo notlint:", `// notlint:${TAG} - ${REASON}`],
      ["marker typo xlint:", `// xlint:${TAG} - ${REASON}`],
      ["marker typo x-lint:", `// x-lint:${TAG} - ${REASON}`],
      ["marker typo lintx:", `// lintx:${TAG} - ${REASON}`],
      ["tag suffix typo", `// lint:${TAG}-extra - ${REASON}`],
      ["tag prefix typo", `// lint:x${TAG} - ${REASON}`],
      ["tag underscore-extended typo", `// lint:${TAG}_extra - ${REASON}`],
      ["prose embedding", `// see lint:${TAG}-policy docs for detail`],
      ["single-line block comment", `/* lint:${TAG} - ${REASON} */`],
    ])("%s", (_label, line) => {
      writeSample([line]);
      expect(checkFrontendUsage(root).map((issue) => issue.message)).toEqual([
        "CCW000: closed contract widened to a raw primitive target",
      ]);
    });

    it("multi-line block comment with marker on an interior line", () => {
      writeSample(["/*", ` * lint:${TAG} - ${REASON}`, " */"]);
      expect(checkFrontendUsage(root).map((issue) => issue.message)).toEqual([
        "CCW000: closed contract widened to a raw primitive target",
      ]);
    });
  });

  it("keeps primitive-type-exempt from suppressing CCW000, and CCW exemption from suppressing SEMTYP004", () => {
    writeSample([`// lint:primitive-type-exempt - ${REASON}`]);
    expect(checkFrontendUsage(root).map((issue) => issue.message)).toEqual([
      "CCW000: closed contract widened to a raw primitive target",
      expect.stringContaining("SEMTYP004:"),
    ]);
  });

  it("is reachable through the runCheck() alias", () => {
    writeSample([`// lint:${TAG} - ${REASON}`]);
    expect(runCheck(root)).toEqual([]);
  });
});
