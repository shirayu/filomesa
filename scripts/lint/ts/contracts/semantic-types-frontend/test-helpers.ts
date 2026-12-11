import fs from "node:fs";
import os from "node:os";
import path from "node:path";

type JsonObject = { [key: string]: unknown };

export const semanticTestIdentifier = (identifier: JsonObject): JsonObject => ({
  python_type: "TestSemanticType",
  owner: "semantic type test fixture",
  parser: "test fixture boundary",
  boundaries: ["test"],
  ...identifier,
});

export const setupTestRoot = (): string => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "test-semantic-types-"));
  fs.mkdirSync(path.join(root, "frontend/src"), { recursive: true });
  fs.mkdirSync(path.join(root, "config/policy"), { recursive: true });
  fs.mkdirSync(path.join(root, "config/schema"), { recursive: true });
  fs.copyFileSync(
    path.resolve(process.cwd(), "config/schema/semantic-types-policy.gen.json"),
    path.join(root, "config/schema/semantic-types-policy.gen.json"),
  );
  fs.copyFileSync(
    path.resolve(process.cwd(), "config/schema/semantic-types-policy.gen.sha256"),
    path.join(root, "config/schema/semantic-types-policy.gen.sha256"),
  );
  fs.writeFileSync(
    path.join(root, "tsconfig.json"),
    JSON.stringify({
      schema_version: 1,
      compilerOptions: { noLib: true, strict: true, types: [] },
      include: ["frontend/src"],
    }),
  );
  fs.writeFileSync(
    path.join(root, "config/policy/semantic-types.json"),
    JSON.stringify({
      schema_version: 1,
      unregistered_id_matchers: [
        { kind: "exact_match", value: "id" },
        { kind: "suffix", value: "_id" },
        { kind: "suffix", value: "_ids" },
        { kind: "suffix", value: "Id", require_longer_than: 2 },
        { kind: "suffix", value: "Ids", require_longer_than: 3 },
      ],
      excluded_name_matchers: [{ kind: "partial_match", value: "vendor" }],
      diagnostic_codes: {
        SEMTYP001: "unclassified primitive identifier",
        SEMTYP002: "incorrect semantic identifier type",
        SEMTYP003: "unauthorized semantic identifier assertion",
        SEMTYP004: "invalid semantic identifier exemption",
        SEMTYP005: "semantic identifier policy or artifact mismatch",
        SEMTYP006: "raw byte-size unit conversion outside sanctioned formatter",
        SEMTYP007: "semantic identifier exemption budget exceeded",
        SEMTYP011: "primitive to brand cast bypassing generated parser",
        SEMTYP012: "trusted brand constructor argument cast to never",
      },
      exemption_reasons: {
        forbidden_terms: [
          "todo",
          "temporary",
          "fix later",
          "because needed",
          "transport boundary, not yet migrated to branded type",
          " local identifier",
        ],
        minimum_length: 12,
      },
      identifiers: [
        {
          category: "session",
          python_type: "SessionId",
          runtime: "string",
          owner: "semantic type test fixture",
          parser: "test fixture boundary",
          boundaries: ["test"],
          generate_frontend_brand: true,
          names: ["session_id", "chat_id"],
          typescript_type: "SessionId",
        },
        {
          category: "message",
          python_type: "MessageId",
          runtime: "string",
          owner: "semantic type test fixture",
          parser: "test fixture boundary",
          boundaries: ["test"],
          generate_frontend_brand: true,
          names: ["message_id"],
          typescript_type: "MessageId",
        },
        {
          category: "byte_size",
          python_type: "ByteSize",
          runtime: "integer",
          owner: "semantic type test fixture",
          parser: "test fixture boundary",
          boundaries: ["test"],
          generate_frontend_brand: true,
          names: ["size_bytes"],
          matchers: [
            { kind: "suffix", value: "_size_bytes" },
            { kind: "suffix", value: "SizeBytes", require_longer_than: 9 },
            { kind: "suffix", value: "_kb" },
            { kind: "suffix", value: "Kb", require_longer_than: 2 },
            { kind: "suffix", value: "_max_bytes" },
            { kind: "suffix", value: "MaxBytes", require_longer_than: 8 },
            { kind: "suffix", value: "_threshold_bytes" },
            { kind: "suffix", value: "ThresholdBytes", require_longer_than: 14 },
            { kind: "suffix", value: "_total_max_bytes" },
            { kind: "suffix", value: "TotalMaxBytes", require_longer_than: 13 },
            { kind: "partial_match", value: "file_size" },
            { kind: "partial_match", value: "filesize" },
            { kind: "partial_match", value: "image_size" },
          ],
          typescript_type: "ByteSize",
          frontend_enforcement: "always",
        },
        {
          category: "duration_milliseconds",
          python_type: "DurationMilliseconds",
          runtime: "integer",
          owner: "semantic type test fixture",
          parser: "test fixture boundary",
          boundaries: ["test"],
          generate_frontend_brand: true,
          frontend_enforcement: "always",
          names: ["duration_ms"],
          matchers: [
            { kind: "suffix", value: "_duration_ms" },
            { kind: "suffix", value: "DurationMs", require_longer_than: 10 },
          ],
          typescript_type: "DurationMilliseconds",
        },
        {
          category: "auth_session_generation",
          python_type: "AuthSessionGeneration",
          runtime: "integer",
          owner: "semantic type test fixture",
          parser: "test fixture boundary",
          boundaries: ["test"],
          generate_frontend_brand: true,
          frontend_enforcement: "always",
          names: ["auth_session_generation"],
          matchers: [
            { kind: "suffix", value: "_auth_session_generation" },
            { kind: "suffix", value: "AuthSessionGeneration", require_longer_than: 21 },
          ],
          typescript_type: "AuthSessionGeneration",
        },
        {
          category: "chat_boundary_key",
          python_type: "ChatBoundaryKey",
          runtime: "string",
          owner: "semantic type test fixture",
          parser: "test fixture boundary",
          boundaries: ["test"],
          generate_frontend_brand: true,
          frontend_enforcement: "always",
          names: ["boundary_key"],
          matchers: [{ kind: "suffix", value: "BoundaryKey", require_longer_than: 11 }],
          typescript_type: "ChatBoundaryKey",
        },
      ],
      forbidden_frontend_casts: [
        {
          from_type: "ChatBoundaryKey",
          to_type: "SessionId",
          diagnostic_code: "SEMTYP009",
          message: "ChatBoundaryKey and SessionId must not be cast to each other; use chat boundary helpers.",
        },
      ],
      forbidden_frontend_comparisons: [
        {
          from_type: "ChatBoundaryKey",
          to_type: "SessionId",
          diagnostic_code: "SEMTYP010",
          message: "Compare ChatBoundaryKey values to ChatBoundaryKey values, not raw SessionId values.",
        },
      ],
      allowed_categories: ["transport", "local", "external", "false_positive"],
      backend_allowed_contexts: [],
      backend_structured_contexts: [],
      frontend_exemption_budget: {
        max_total: 1000,
        by_reason: Object.fromEntries(
          [
            "DOM control identifier",
            "DOM element identifier",
            "TODO",
            "TODO migrate later",
            "client-side local identifier",
            "client-side local upload identifier",
            "client-side replacement callback identifier",
            "external wire identifier",
            "external workflow execution record identifier",
            "generated transport identifier",
            "legitimate reason text here",
            "legacy message transport boundary",
            "legacy serialization boundary, tracked in TICKET-1",
            "legacy session transport boundary",
            "local UI list key, not a domain identifier",
            "route param boundary, parsed immediately below",
            "transport boundary, not yet migrated to branded type",
            "unnecessary semantic identifier exemption",
            "unnecessary typed identifier exemption",
            "wire callback input",
          ].map((reason) => [reason, 1000]),
        ),
      },
    }),
  );
  return root;
};

export const teardownTestRoot = (root: string): void => {
  fs.rmSync(root, { recursive: true, force: true });
};
