import fs from "node:fs";
import path from "node:path";
import { checkFrontendUsage } from "./check-semantic-types-frontend";
import { setupTestRoot, teardownTestRoot } from "./test-helpers";

describe("semantic identifier frontend scanner: chat boundary bypasses", () => {
  let root: string;

  beforeEach(() => {
    root = setupTestRoot();
  });

  afterEach(() => {
    teardownTestRoot(root);
  });

  it("rejects non-UUID SessionId literals passed to trusted converters", () => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        "declare const brand: unique symbol;",
        "type SessionId = string & { readonly [brand]: 'SessionId' };",
        "declare function trustedSessionId(value: string): SessionId;",
        "const sessionId = trustedSessionId('__temp__' as never);",
        "void sessionId;",
      ].join("\n"),
    );

    expect(checkFrontendUsage(root).map((issue) => issue.message)).toEqual([
      'SEMTYP008: trustedSessionId() must not brand non-UUID SessionId literal "__temp__"',
    ]);
  });

  it("allows UUID SessionId literals in trusted converters", () => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        "declare const brand: unique symbol;",
        "type SessionId = string & { readonly [brand]: 'SessionId' };",
        "declare function trustedSessionId(value: string): SessionId;",
        "const sessionId = trustedSessionId('00000000-0000-4000-8000-000000000001');",
        "void sessionId;",
      ].join("\n"),
    );

    expect(checkFrontendUsage(root)).toEqual([]);
  });

  it("rejects casts between ChatBoundaryKey and SessionId", () => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        "declare const brand: unique symbol;",
        "type SessionId = string & { readonly [brand]: 'SessionId' };",
        "type ChatBoundaryKey = string & { readonly [brand]: 'ChatBoundaryKey' };",
        "declare const boundaryKey: ChatBoundaryKey;",
        "const sessionId = boundaryKey as unknown as SessionId;",
        "void sessionId;",
      ].join("\n"),
    );

    expect(checkFrontendUsage(root).map((issue) => issue.message)).toContain(
      "SEMTYP009: ChatBoundaryKey and SessionId must not be cast to each other; use chat boundary helpers.",
    );
  });

  it("rejects primitive chat boundary key declarations", () => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        "declare const brand: unique symbol;",
        "type ChatBoundaryKey = string & { readonly [brand]: 'ChatBoundaryKey' };",
        "const boundaryKey: string = 'chat-boundary:temp';",
        "void boundaryKey;",
      ].join("\n"),
    );

    expect(checkFrontendUsage(root).map((issue) => issue.message)).toEqual([
      'SEMTYP002: "boundaryKey" must use ChatBoundaryKey, found string',
    ]);
  });

  it("rejects direct comparison between ChatBoundaryKey and SessionId", () => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        "declare const brand: unique symbol;",
        "type SessionId = string & { readonly [brand]: 'SessionId' };",
        "type ChatBoundaryKey = string & { readonly [brand]: 'ChatBoundaryKey' };",
        "declare const boundaryKey: ChatBoundaryKey;",
        "declare const sessionId: SessionId;",
        "const matches = boundaryKey === sessionId;",
        "void matches;",
      ].join("\n"),
    );

    expect(checkFrontendUsage(root).map((issue) => issue.message)).toEqual([
      "SEMTYP010: Compare ChatBoundaryKey values to ChatBoundaryKey values, not raw SessionId values.",
    ]);
  });
});
