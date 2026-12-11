import fs from "node:fs";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { checkFrontendUsage } from "./check-semantic-types-frontend";
import { setupTestRoot, teardownTestRoot } from "./test-helpers";

const REASON = "legitimate reason text here";

describe("checkFrontendUsage: primitive-type-exempt unused scan is comment-only", () => {
  let root: string;

  beforeEach(() => {
    root = setupTestRoot();
  });

  afterEach(() => {
    teardownTestRoot(root);
  });

  const writeSample = (source: string, fileName = "sample.ts"): void => {
    fs.writeFileSync(path.join(root, "frontend/src", fileName), source);
  };

  describe("negative: tag-like text outside a line comment is not a directive", () => {
    it.each([
      ["string literal", `const marker = "lint: primitive-type-exempt - ${REASON}";\nvoid marker;\n`],
      [
        "template literal",
        ["const marker = " + "`lint: primitive-type-exempt - " + "$" + "{REASON}`;", "void marker;"].join("\n"),
      ],
      ["regex literal", "const marker = /lint: primitive-type-exempt - x/;\nvoid marker;\n"],
      ["single-line block comment", `/* lint: primitive-type-exempt - ${REASON} */\nconst value = 1;\nvoid value;\n`],
    ])("%s", (_label, source) => {
      writeSample(source);
      expect(checkFrontendUsage(root)).toEqual([]);
    });

    it("JSX text", () => {
      writeSample(
        [
          "const Component = () => {",
          `  return <div>lint: primitive-type-exempt - ${REASON}</div>;`,
          "};",
          "void Component;",
        ].join("\n"),
        "sample.tsx",
      );
      expect(checkFrontendUsage(root)).toEqual([]);
    });
  });

  it("still reports an unused primitive-type-exempt directive written as a real line comment", () => {
    writeSample([`// lint: primitive-type-exempt - ${REASON}`, "const value = 1;", "void value;"].join("\n"));
    expect(checkFrontendUsage(root).map((issue) => issue.message)).toEqual([
      "SEMTYP004: exemption is unused or misplaced",
    ]);
  });

  it("consumes a real line comment directive that follows JSX in the same TSX file", () => {
    writeSample(
      [
        "const Component = () => {",
        "  return <div>static label</div>;",
        "};",
        "void Component;",
        `// lint: primitive-type-exempt - ${REASON}`,
        "const elementId: string = 'dom';",
        "void elementId;",
      ].join("\n"),
      "sample.tsx",
    );
    expect(checkFrontendUsage(root)).toEqual([]);
  });
});
