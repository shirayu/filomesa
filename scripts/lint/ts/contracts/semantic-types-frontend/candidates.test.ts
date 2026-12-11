import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import ts from "@typescript/typescript6";
import { afterEach, describe, expect, it } from "vitest";
import {
  classify,
  expectedType,
  frontendEnforcementMode,
  isByteSizeName,
  isCandidateName,
  matchesName,
  type NameMatcher,
  type Policy,
  semanticTypeName,
  shouldScan,
} from "./candidates";

type MatcherCase = {
  description: string;
  matcher: NameMatcher;
  names: Array<{ name: string; matches: boolean }>;
};

const matcherCasesPath = path.resolve(process.cwd(), "tests/fixtures/semantic_types/name_matcher_cases.json");
const matcherCases = JSON.parse(fs.readFileSync(matcherCasesPath, "utf8")) as { cases: MatcherCase[] };

const policy = (overrides: Partial<Policy> = {}): Policy => ({
  unregistered_id_matchers: [
    { kind: "suffix", value: "_id" },
    { kind: "suffix", value: "Id", require_longer_than: 2 },
  ],
  excluded_name_matchers: [{ kind: "partial_match", value: "vendor" }],
  exemption_reasons: { forbidden_terms: ["todo"], minimum_length: 12 },
  identifiers: [
    {
      category: "session",
      generate_frontend_brand: true,
      names: ["session_id"],
      matchers: [
        { kind: "suffix", value: "_session_id", require_longer_than: 11 },
        { kind: "suffix", value: "SessionId", require_longer_than: 9 },
      ],
      typescript_type: "SessionId",
      frontend_enforcement: "always",
    },
    {
      category: "message",
      generate_frontend_brand: true,
      names: ["message_id"],
      typescript_type: "MessageId",
    },
    {
      category: "backend_only",
      generate_frontend_brand: true,
      enforcement_scope: ["backend"],
      names: ["backend_id"],
      typescript_type: "BackendId",
    },
    {
      category: "byte_size",
      generate_frontend_brand: true,
      names: ["size_bytes"],
      matchers: [
        { kind: "suffix", value: "_max_bytes", require_longer_than: 10 },
        { kind: "suffix", value: "MaxBytes", require_longer_than: 8 },
      ],
      typescript_type: "ByteSize",
      frontend_enforcement: "always",
    },
  ],
  ...overrides,
});

const tempDirs: string[] = [];

afterEach(() => {
  for (const dir of tempDirs.splice(0)) {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

const typeOfVariable = (source: string, variableName: string): ts.Type => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "semantic-candidates-"));
  tempDirs.push(root);
  const file = path.join(root, "sample.ts");
  fs.writeFileSync(file, source);
  const program = ts.createProgram([file], { noLib: true, strict: true });
  const checker = program.getTypeChecker();
  const sourceFile = program.getSourceFile(file);
  if (!sourceFile) throw new Error("source file was not created");

  let found: ts.Identifier | undefined;
  const visit = (node: ts.Node): void => {
    if (ts.isVariableDeclaration(node) && ts.isIdentifier(node.name) && node.name.text === variableName) {
      found = node.name;
    }
    ts.forEachChild(node, visit);
  };
  visit(sourceFile);
  if (!found) throw new Error(`variable ${variableName} was not found`);
  return checker.getTypeAtLocation(found);
};

describe("semantic type frontend candidate helpers", () => {
  it.each(matcherCases.cases)("matches shared NameMatcher fixture: $description", ({ matcher, names }) => {
    for (const testCase of names) {
      expect(matchesName(matcher, testCase.name)).toBe(testCase.matches);
    }
  });

  it("matches prefix and suffix policies at require_longer_than boundaries", () => {
    const testPolicy = policy({
      identifiers: [
        {
          category: "run",
          generate_frontend_brand: true,
          names: ["run_id"],
          matchers: [
            { kind: "prefix", value: "run_", require_longer_than: 4 },
            { kind: "prefix", value: "run", require_longer_than: 3 },
            { kind: "suffix", value: "_token", require_longer_than: 6 },
            { kind: "suffix", value: "Token", require_longer_than: 5 },
          ],
          typescript_type: "RunId",
          frontend_enforcement: "always",
        },
      ],
    });

    expect(isCandidateName("run", testPolicy)).toBe(false);
    expect(isCandidateName("run_id", testPolicy)).toBe(true);
    expect(isCandidateName("runId", testPolicy)).toBe(true);
    expect(isCandidateName("token", testPolicy)).toBe(false);
    expect(isCandidateName("auth_token", testPolicy)).toBe(true);
    expect(isCandidateName("authToken", testPolicy)).toBe(true);
  });

  it("uses frontend enforcement scope defaults and excludes backend-only identifiers", () => {
    const testPolicy = policy();

    expect(expectedType("sessionId", testPolicy)).toBe("SessionId");
    expect(frontendEnforcementMode("sessionId", testPolicy)).toBe("always");
    expect(expectedType("backend_id", testPolicy)).toBeUndefined();
  });

  it("does not return a semantic type name for unions containing multiple semantic brands", () => {
    const type = typeOfVariable(
      [
        'type SessionId = string & { readonly __brand: "SessionId" };',
        'type MessageId = string & { readonly __brand: "MessageId" };',
        "declare const mixed: SessionId | MessageId;",
      ].join("\n"),
      "mixed",
    );

    expect(semanticTypeName(type, policy())).toBeUndefined();
  });

  it("filters generated, fixture, test, and declaration files from scanning", () => {
    const root = "/repo";

    expect(shouldScan("/repo/frontend/src/features/chat/file.ts", root)).toBe(true);
    expect(shouldScan("/repo/frontend/src/types/api/client.gen.ts", root)).toBe(false);
    expect(shouldScan("/repo/frontend/src/types/workflow/contracts.gen.ts", root)).toBe(false);
    expect(shouldScan("/repo/frontend/src/features/chat/__fixtures__/sample.ts", root)).toBe(false);
    expect(shouldScan("/repo/frontend/src/features/chat/__tests__/sample.ts", root)).toBe(false);
    expect(shouldScan("/repo/frontend/src/features/chat/sample.test.tsx", root)).toBe(false);
    expect(shouldScan("/repo/frontend/src/features/chat/sample.spec.ts", root)).toBe(false);
    expect(shouldScan("/repo/frontend/src/features/chat/sample.spec.tsx", root)).toBe(false);
    expect(shouldScan("/repo/frontend/src/features/chat/types.d.ts", root)).toBe(false);
  });

  it("classifies domain, local, external, false-positive, and byte-size names", () => {
    const testPolicy = policy();

    expect(classify("sessionId", testPolicy)).toBe("domain");
    expect(classify("eventId", testPolicy)).toBe("local");
    expect(classify("vendorUploadId", testPolicy)).toBe("external");
    expect(
      classify("externalModelId", policy({ excluded_name_matchers: [{ kind: "prefix", value: "external_" }] })),
    ).toBe("external");
    expect(classify("id", testPolicy)).toBe("false_positive");
    expect(classify("uploadId", testPolicy)).toBe("transport");
    expect(isByteSizeName("max_bytes", testPolicy)).toBe(false);
    expect(isByteSizeName("upload_max_bytes", testPolicy)).toBe(true);
    expect(isByteSizeName("MaxBytes", testPolicy)).toBe(false);
    expect(isByteSizeName("uploadMaxBytes", testPolicy)).toBe(true);
  });

  it("classifies a registered identifier as domain even when its name contains an excluded token", () => {
    const testPolicy = policy({
      excluded_name_matchers: [{ kind: "partial_match", value: "vendor" }],
      identifiers: [
        {
          category: "vendor_session",
          generate_frontend_brand: true,
          names: ["vendor_session_id"],
          typescript_type: "VendorSessionId",
          frontend_enforcement: "always",
        },
      ],
    });

    expect(classify("vendor_session_id", testPolicy)).toBe("domain");
    expect(isCandidateName("vendor_session_id", testPolicy)).toBe(true);
  });

  it("treats matcher-based registration consistently between candidate detection and classification", () => {
    // Use a matcher shape the shared unregistered_id_matchers fixture ("_id"/"Id" suffix)
    // would not itself flag, so any candidate detection here is attributable only to this
    // specific identifier's own matcher, isolating the behavior under test.
    const migratedOnlyWithMatcher = policy({
      identifiers: [
        {
          category: "audit_token",
          generate_frontend_brand: true,
          names: ["audit_token"],
          matchers: [{ kind: "suffix", value: "_audit_token", require_longer_than: 12 }],
          typescript_type: "AuditToken",
          frontend_enforcement: "migrated_only",
        },
      ],
    });

    // A matcher-only match on a migrated_only identifier is not treated as an
    // authoritative registration, so it must not be a reported candidate either -
    // otherwise it would be flagged as a bare unknown primitive (SEMTYP001)
    // instead of being silently ignored like other migrated_only non-matches.
    expect(isCandidateName("batch_audit_token", migratedOnlyWithMatcher)).toBe(false);
    expect(classify("batch_audit_token", migratedOnlyWithMatcher)).toBe("transport");

    const alwaysWithMatcher = policy({
      identifiers: [
        {
          category: "audit_token",
          generate_frontend_brand: true,
          names: ["audit_token"],
          matchers: [{ kind: "suffix", value: "_audit_token", require_longer_than: 12 }],
          typescript_type: "AuditToken",
          frontend_enforcement: "always",
        },
      ],
    });

    expect(isCandidateName("batch_audit_token", alwaysWithMatcher)).toBe(true);
    expect(classify("batch_audit_token", alwaysWithMatcher)).toBe("domain");
  });
});
