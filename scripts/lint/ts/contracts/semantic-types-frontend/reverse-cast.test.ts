import fs from "node:fs";
import path from "node:path";
import { runCheck } from "./check-semantic-types-frontend";
import { setupTestRoot, teardownTestRoot } from "./test-helpers";

// Minimal stand-in for frontend/src/types/semantic-types.gen.ts: brand types plus their
// trusted/parse constructors. Expectations below are derived from the policy contract
// (registered brands + generated construction sites), not from checker internals.
const CONVERSION_MODULE_RELATIVE = "frontend/src/types/semantic-types.gen.ts";
const CONVERSION_MODULE_SOURCE = [
  "declare const semanticIdentifierBrand: unique symbol;",
  "type SemanticIdentifier<TName extends string, TBase = string> = TBase & {",
  "  readonly [semanticIdentifierBrand]: TName;",
  "};",
  'export type SessionId = SemanticIdentifier<"SessionId">;',
  'export type MessageId = SemanticIdentifier<"MessageId">;',
  'export type DurationMilliseconds = SemanticIdentifier<"DurationMilliseconds", number>;',
  "export type UnregisteredId = string;",
  "type ValidatedUuid = string & { readonly __validatedUuid: unique symbol };",
  "export const trustedSessionId = (value: ValidatedUuid): SessionId => value as unknown as SessionId;",
  "export const parseSessionId = (value: string): SessionId => trustedSessionId(value as ValidatedUuid);",
  "export const trustedMessageId = (value: ValidatedUuid): MessageId => value as unknown as MessageId;",
  "export const parseMessageId = (value: string): MessageId => trustedMessageId(value as ValidatedUuid);",
  "export const trustedDurationMilliseconds = (value: number): DurationMilliseconds =>",
  "  value as unknown as DurationMilliseconds;",
  "export const parseDurationMilliseconds = (value: number): DurationMilliseconds =>",
  "  trustedDurationMilliseconds(value);",
  "",
].join("\n");

const writeConversionModule = (root: string, source: string = CONVERSION_MODULE_SOURCE): void => {
  fs.mkdirSync(path.join(root, "frontend/src/types"), { recursive: true });
  fs.writeFileSync(path.join(root, CONVERSION_MODULE_RELATIVE), source);
};

describe("semantic identifier frontend scanner: reverse cast detection", () => {
  let root: string;

  beforeEach(() => {
    root = setupTestRoot();
    writeConversionModule(root);
  });

  afterEach(() => {
    teardownTestRoot(root);
  });

  it.each([
    {
      syntax: "direct",
      declaration: "declare const raw: string;",
      assertion: "raw as SessionId",
      expected: [
        "SEMTYP003: SessionId assertion is only allowed in trustedSessionId",
        "SEMTYP011: casting to SessionId bypasses the generated parser; construct SessionId with parseSessionId()",
      ],
    },
    {
      syntax: "array",
      declaration: "declare const values: string[];",
      assertion: "values as SessionId[]",
      expected: [
        "SEMTYP011: casting to SessionId[] bypasses the generated parser; construct SessionId with parseSessionId()",
      ],
    },
    {
      syntax: "generic array",
      declaration: "declare const values: string[];",
      assertion: "values as Array<SessionId>",
      expected: [
        "SEMTYP011: casting to Array<SessionId> bypasses the generated parser; construct SessionId with parseSessionId()",
      ],
    },
    {
      syntax: "union",
      declaration: "declare const raw: string | null;",
      assertion: "raw as SessionId | null",
      expected: [
        "SEMTYP003: SessionId assertion is only allowed in trustedSessionId",
        "SEMTYP011: casting to SessionId | null bypasses the generated parser; construct SessionId with parseSessionId()",
      ],
    },
    {
      syntax: "intersection",
      declaration: "declare const raw: string; type Extra = { readonly source: 'fixture' };",
      assertion: "raw as SessionId & Extra",
      expected: [
        "SEMTYP011: casting to SessionId & Extra bypasses the generated parser; construct SessionId with parseSessionId()",
      ],
    },
    {
      syntax: "parenthesized type",
      declaration: "declare const raw: string;",
      assertion: "raw as (SessionId)",
      expected: [
        "SEMTYP003: SessionId assertion is only allowed in trustedSessionId",
        "SEMTYP011: casting to (SessionId) bypasses the generated parser; construct SessionId with parseSessionId()",
      ],
    },
  ])("flags a $syntax assertion to an imported brand", ({ declaration, assertion, expected }) => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        'import { type SessionId } from "./types/semantic-types.gen";',
        declaration,
        `const casted = ${assertion};`,
        "void casted;",
      ].join("\n"),
    );

    expect(runCheck(root).map((issue) => issue.message)).toEqual(expected);
  });

  it("flags trusted constructor calls whose argument is cast to never", () => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        'import { trustedSessionId } from "./types/semantic-types.gen";',
        "declare const input: string;",
        "const sid = trustedSessionId(input as never);",
        "const parenthesized = trustedSessionId((input as never));",
        "void sid;",
        "void parenthesized;",
      ].join("\n"),
    );

    expect(runCheck(root).map((issue) => issue.message)).toEqual([
      "SEMTYP012: trustedSessionId() must not receive an argument cast to never; validate the value with parseSessionId()",
      "SEMTYP012: trustedSessionId() must not receive an argument cast to never; validate the value with parseSessionId()",
    ]);
  });

  it("follows aliased imports to the generated module", () => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        'import { type SessionId as Sid, trustedSessionId as trust } from "./types/semantic-types.gen";',
        "declare const raw: string;",
        "const casted = raw as Sid;",
        "const built = trust(raw as never);",
        "void casted;",
        "void built;",
      ].join("\n"),
    );

    expect(runCheck(root).map((issue) => issue.message)).toEqual([
      "SEMTYP003: SessionId assertion is only allowed in trustedSessionId",
      "SEMTYP011: casting to Sid bypasses the generated parser; construct SessionId with parseSessionId()",
      "SEMTYP012: trustedSessionId() must not receive an argument cast to never; validate the value with parseSessionId()",
    ]);
  });

  it("allows legitimate generated parser and trusted constructor usage", () => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        'import { parseSessionId, trustedDurationMilliseconds } from "./types/semantic-types.gen";',
        "declare const input: string;",
        "const sid = parseSessionId(input);",
        "const duration = trustedDurationMilliseconds(100);",
        "void sid;",
        "void duration;",
      ].join("\n"),
    );

    expect(runCheck(root)).toEqual([]);
  });

  it("ignores locally declared lookalike brand types without import provenance", () => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        "declare const brand: unique symbol;",
        "type SessionId = string & { readonly [brand]: 'SessionId' };",
        "declare const raw: string;",
        "const casted = raw as SessionId;",
        "void casted;",
      ].join("\n"),
    );

    expect(runCheck(root).map((issue) => issue.message)).toEqual([
      "SEMTYP003: SessionId assertion is only allowed in trustedSessionId",
    ]);
  });

  it("ignores generated-module exports that are not registered policy brands", () => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        'import { type UnregisteredId } from "./types/semantic-types.gen";',
        "declare const raw: string;",
        "const casted = raw as UnregisteredId;",
        "void casted;",
      ].join("\n"),
    );

    expect(runCheck(root)).toEqual([]);
  });

  it("ignores the sanctioned construction site inside the generated module", () => {
    expect(runCheck(root)).toEqual([]);
  });

  it("keeps reverse cast checks silent inside the generated module while SEMTYP003 still applies", () => {
    writeConversionModule(
      root,
      [
        "declare const semanticIdentifierBrand: unique symbol;",
        "type SemanticIdentifier<TName extends string, TBase = string> = TBase & {",
        "  readonly [semanticIdentifierBrand]: TName;",
        "};",
        'export type SessionId = SemanticIdentifier<"SessionId">;',
        "type ValidatedUuid = string & { readonly __validatedUuid: unique symbol };",
        "declare const stray: string;",
        "export const trustedSessionId = (value: ValidatedUuid): SessionId => {",
        "  void value;",
        "  return trustedSessionId(stray as never);",
        "};",
        "export const strayCasted = stray as SessionId;",
        "",
      ].join("\n"),
    );

    expect(runCheck(root).map((issue) => issue.message)).toEqual([
      "SEMTYP003: SessionId assertion is only allowed in trustedSessionId",
    ]);
  });

  it.each([
    { marker: "/test/", relative: "frontend/src/test/reverse-cast.ts", module: "../types/semantic-types.gen" },
    {
      marker: "/test-utils/",
      relative: "frontend/src/test-utils/reverse-cast.ts",
      module: "../types/semantic-types.gen",
    },
    {
      marker: ".fixtures.",
      relative: "frontend/src/features/reverse-cast.fixtures.ts",
      module: "../types/semantic-types.gen",
    },
    {
      marker: ".test-helpers.",
      relative: "frontend/src/features/reverse-cast.test-helpers.ts",
      module: "../types/semantic-types.gen",
    },
    {
      marker: ".test-utils.",
      relative: "frontend/src/features/reverse-cast.test-utils.ts",
      module: "../types/semantic-types.gen",
    },
    {
      marker: ".test.utils.",
      relative: "frontend/src/features/reverse-cast.test.utils.ts",
      module: "../types/semantic-types.gen",
    },
    {
      marker: ".testUtils.",
      relative: "frontend/src/features/reverse-cast.testUtils.ts",
      module: "../types/semantic-types.gen",
    },
  ])(
    "flags reverse casts inside the former $marker test-support marker path like any other scan target",
    ({ relative, module }) => {
      const file = path.join(root, relative);
      fs.mkdirSync(path.dirname(file), { recursive: true });
      fs.writeFileSync(
        file,
        [
          `import { type SessionId as Sid, trustedSessionId } from "${module}";`,
          "declare const raw: string;",
          "export const casted = raw as Sid;",
          "export const built = trustedSessionId(raw as never);",
        ].join("\n"),
      );

      expect(runCheck(root).map((issue) => issue.message)).toEqual([
        "SEMTYP003: SessionId assertion is only allowed in trustedSessionId",
        "SEMTYP011: casting to Sid bypasses the generated parser; construct SessionId with parseSessionId()",
        "SEMTYP012: trustedSessionId() must not receive an argument cast to never; validate the value with parseSessionId()",
      ]);
    },
  );

  it("ignores patterns in test files and generated API clients", () => {
    fs.mkdirSync(path.join(root, "frontend/src/types/api"), { recursive: true });
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.test.ts"),
      [
        'import { type SessionId, trustedSessionId } from "./types/semantic-types.gen";',
        "declare const raw: string;",
        "const casted = raw as SessionId;",
        "const built = trustedSessionId(raw as never);",
        "void casted;",
        "void built;",
      ].join("\n"),
    );
    fs.writeFileSync(
      path.join(root, "frontend/src/types/api/zod.gen.ts"),
      [
        'import { type SessionId } from "../semantic-types.gen";',
        "declare const raw: string;",
        "export const casted = raw as SessionId;",
      ].join("\n"),
    );

    expect(runCheck(root)).toEqual([]);
  });
});
