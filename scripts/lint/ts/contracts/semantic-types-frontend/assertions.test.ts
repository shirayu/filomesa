import fs from "node:fs";
import path from "node:path";
import { checkFrontendUsage } from "./check-semantic-types-frontend";
import { setupTestRoot, teardownTestRoot } from "./test-helpers";

describe("semantic identifier frontend scanner: brand assertions", () => {
  let root: string;

  beforeEach(() => {
    root = setupTestRoot();
  });

  afterEach(() => {
    teardownTestRoot(root);
  });

  it("rejects brand assertions outside the trusted conversion symbol", () => {
    fs.mkdirSync(path.join(root, "frontend/src/types"), { recursive: true });
    fs.writeFileSync(
      path.join(root, "frontend/src/types/semantic-types.gen.ts"),
      [
        "declare const brand: unique symbol;",
        "type SessionId = string & { readonly [brand]: 'SessionId' };",
        "const trustedSessionId = (value: string): SessionId => value as SessionId;",
        "const bypass = (value: string): SessionId => value as unknown as SessionId;",
        "void trustedSessionId;",
        "void bypass;",
      ].join("\n"),
    );

    expect(checkFrontendUsage(root).map((issue) => issue.message)).toEqual([
      "SEMTYP003: SessionId assertion is only allowed in trustedSessionId",
    ]);
  });

  it("allows trustedXXX assertions inside the generated conversion module", () => {
    fs.mkdirSync(path.join(root, "frontend/src/types"), { recursive: true });
    fs.writeFileSync(
      path.join(root, "frontend/src/types/semantic-types.gen.ts"),
      [
        "declare const brand: unique symbol;",
        "type SessionId = string & { readonly [brand]: 'SessionId' };",
        "const trustedSessionId = (value: string): SessionId => value as SessionId;",
        "void trustedSessionId;",
      ].join("\n"),
    );

    expect(checkFrontendUsage(root)).toEqual([]);
  });

  it("rejects trustedXXX-named wrapper assertions outside the generated conversion module", () => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        "declare const brand: unique symbol;",
        "type SessionId = string & { readonly [brand]: 'SessionId' };",
        "const trustedSessionId = (value: string): SessionId => value as SessionId;",
        "void trustedSessionId;",
      ].join("\n"),
    );

    expect(checkFrontendUsage(root).map((issue) => issue.message)).toEqual([
      "SEMTYP003: SessionId assertion is only allowed in trustedSessionId",
    ]);
  });
});
