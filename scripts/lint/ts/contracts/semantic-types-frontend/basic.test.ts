import fs from "node:fs";
import path from "node:path";
import { runCheck } from "./check-semantic-types-frontend";
import { semanticTestIdentifier, setupTestRoot, teardownTestRoot } from "./test-helpers";

describe("semantic identifier frontend scanner: basic classification", () => {
  let root: string;

  beforeEach(() => {
    root = setupTestRoot();
  });

  afterEach(() => {
    teardownTestRoot(root);
  });

  it("rejects unknown inferred and destructured ID candidates", () => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        "const source = { tenantId: 'tenant', sessionId: 'session' };",
        "const { tenantId, sessionId } = source;",
        "void tenantId;",
        "void sessionId;",
      ].join("\n"),
    );

    expect(runCheck(root).map((issue) => issue.message)).toEqual([
      'SEMTYP001: unknown primitive identifier "tenantId" requires policy or exemption',
      'SEMTYP001: unknown primitive identifier "tenantId" requires policy or exemption',
    ]);
  });

  it("skips excluded name tokens from policy", () => {
    fs.writeFileSync(path.join(root, "frontend/src/sample.ts"), "const vendorId: string = 'vendor';\n");

    expect(runCheck(root)).toEqual([]);
  });

  it("skips bare id false positives", () => {
    fs.writeFileSync(path.join(root, "frontend/src/sample.ts"), "const id: string = 'dom';\n");

    expect(runCheck(root)).toEqual([]);
  });

  it("rejects placeholder exemption reasons", () => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        "// lint: primitive-type-exempt - TODO migrate later",
        "const uploadId: string = 'upload';",
        "void uploadId;",
      ].join("\n"),
    );

    expect(runCheck(root).map((issue) => issue.message)).toEqual([
      'SEMTYP001: unknown primitive identifier "uploadId" requires policy or exemption',
      "SEMTYP004: reason is missing, too short, or contains a placeholder term",
    ]);
  });

  it("rejects the retired transport migration exemption reason", () => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        "// lint: primitive-type-exempt - transport boundary, not yet migrated to branded type",
        "const uploadId: string = 'upload';",
        "void uploadId;",
      ].join("\n"),
    );

    expect(runCheck(root).map((issue) => issue.message)).toEqual([
      'SEMTYP001: unknown primitive identifier "uploadId" requires policy or exemption',
      "SEMTYP004: reason is missing, too short, or contains a placeholder term",
    ]);
  });

  it("rejects the retired generic local identifier exemption reason", () => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        "// lint: primitive-type-exempt - client-side local identifier",
        "const uploadId: string = 'upload';",
        "void uploadId;",
      ].join("\n"),
    );

    expect(runCheck(root).map((issue) => issue.message)).toEqual([
      'SEMTYP001: unknown primitive identifier "uploadId" requires policy or exemption',
      "SEMTYP004: reason is missing, too short, or contains a placeholder term",
    ]);
  });

  it("enforces frontend exemption budgets from policy", () => {
    const policyPath = path.join(root, "config/policy/semantic-types.json");
    const policy = JSON.parse(fs.readFileSync(policyPath, "utf8"));
    policy.frontend_exemption_budget = {
      max_total: 1,
      by_reason: { "DOM control identifier": 0 },
    };
    fs.writeFileSync(policyPath, JSON.stringify(policy));
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        "// lint: primitive-type-exempt - DOM control identifier",
        "const uploadId: string = 'upload';",
        "void uploadId;",
      ].join("\n"),
    );

    expect(runCheck(root).map((issue) => issue.message)).toEqual([
      'SEMTYP007: frontend semantic exemption reason "DOM control identifier" has 1, budget 0',
    ]);
  });

  it("skips callable ID names while continuing to check their parameters", () => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        "interface Callbacks {",
        "  updateUploadId(uploadId: string): void;",
        "  parseUploadId: <T>(uploadId: string, value: T) => void;",
        "}",
        "function replaceUploadId(uploadId: string): void;",
        "function replaceUploadId(uploadId: string): void {}",
        "const updateUploadId = (uploadId: string): void => {};",
        "void updateUploadId;",
      ].join("\n"),
    );

    expect(runCheck(root).map((issue) => `${issue.line}:${issue.message}`)).toEqual([
      '2:SEMTYP001: unknown primitive identifier "uploadId" requires policy or exemption',
      '3:SEMTYP001: unknown primitive identifier "uploadId" requires policy or exemption',
      '5:SEMTYP001: unknown primitive identifier "uploadId" requires policy or exemption',
      '6:SEMTYP001: unknown primitive identifier "uploadId" requires policy or exemption',
      '7:SEMTYP001: unknown primitive identifier "uploadId" requires policy or exemption',
    ]);
  });

  it("keeps noncallable ID values in scope", () => {
    fs.writeFileSync(path.join(root, "frontend/src/sample.ts"), "const currentUploadId: string = 'upload';\n");

    expect(runCheck(root).map((issue) => issue.message)).toEqual([
      'SEMTYP001: unknown primitive identifier "currentUploadId" requires policy or exemption',
    ]);
  });

  it("detects unregistered snake_case _max_bytes and _threshold_bytes byte-size fields", () => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        "const message_text_max_bytes: number = 1_048_576;",
        "const small_image_quality_threshold_bytes: number = 153_600;",
        "void message_text_max_bytes;",
        "void small_image_quality_threshold_bytes;",
      ].join("\n"),
    );

    expect(runCheck(root).map((issue) => issue.message)).toEqual([
      'SEMTYP002: "message_text_max_bytes" must use ByteSize, found number',
      'SEMTYP002: "small_image_quality_threshold_bytes" must use ByteSize, found number',
    ]);
  });

  it("detects unregistered camelCase MaxBytes and ThresholdBytes byte-size fields", () => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        "const textAttachmentMaxBytes: number = 102_400;",
        "const smallImageQualityThresholdBytes: number = 153_600;",
        "void textAttachmentMaxBytes;",
        "void smallImageQualityThresholdBytes;",
      ].join("\n"),
    );

    expect(runCheck(root).map((issue) => issue.message)).toEqual([
      'SEMTYP002: "textAttachmentMaxBytes" must use ByteSize, found number',
      'SEMTYP002: "smallImageQualityThresholdBytes" must use ByteSize, found number',
    ]);
  });

  it("does not flag camelCase identifiers shorter than the MaxBytes suffix pattern", () => {
    fs.writeFileSync(path.join(root, "frontend/src/sample.ts"), "const maxBytes: number = 10;\nvoid maxBytes;\n");

    expect(runCheck(root)).toEqual([]);
  });

  it("does not apply backend-only identifier families to frontend candidates", () => {
    const policyPath = path.join(root, "config/policy/semantic-types.json");
    const policy = JSON.parse(fs.readFileSync(policyPath, "utf8"));
    policy.identifiers.push(
      semanticTestIdentifier({
        category: "execution",
        runtime: "string",
        generate_frontend_brand: false,
        names: ["execution_id"],
        typescript_type: "ExecutionId",
        enforcement_scope: ["backend"],
      }),
    );
    fs.writeFileSync(policyPath, JSON.stringify(policy));
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        "// lint: primitive-type-exempt - generated transport identifier",
        "const executionId: string = 'execution';",
        "void executionId;",
      ].join("\n"),
    );

    expect(runCheck(root)).toEqual([]);
  });

  it("detects unregistered ID candidates in object literal property assignments", () => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      ["const payload = { tenantId: 'tenant' };", "void payload;"].join("\n"),
    );

    expect(runCheck(root).map((issue) => issue.message)).toEqual([
      'SEMTYP001: unknown primitive identifier "tenantId" requires policy or exemption',
    ]);
  });

  it("honors an exemption comment placed directly above a property assignment", () => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        "const payload = {",
        "  // lint: primitive-type-exempt - local UI list key, not a domain identifier",
        "  tenantId: 'tenant',",
        "};",
        "void payload;",
      ].join("\n"),
    );

    expect(runCheck(root)).toEqual([]);
  });

  it("does not scan property assignments inside the generated semantic-types module", () => {
    fs.mkdirSync(path.join(root, "frontend/src/types"), { recursive: true });
    fs.writeFileSync(
      path.join(root, "frontend/src/types/semantic-types.gen.ts"),
      ["const payload = { tenantId: 'tenant' };", "void payload;"].join("\n"),
    );

    expect(runCheck(root)).toEqual([]);
  });

  it("permits newly registered domain concept identifiers in policy", () => {
    const policyPath = path.join(root, "config/policy/semantic-types.json");
    const policy = JSON.parse(fs.readFileSync(policyPath, "utf8"));
    const messageCategory = policy.identifiers.find(
      (i: { category: string; names: string[] }) => i.category === "message",
    );
    // config/policy/semantic-types.json registers only the snake_case spelling; the scanner derives
    // the camelCase match by normalizing the scanned identifier (see toSnakeCase in
    // candidates.ts), so a camelCase entry here is neither needed nor
    // (as of the snake_case-only IdentifierPolicy.names contract) permitted in the real policy.
    messageCategory.names.push(
      "parent_id",
      "continuation_source_id",
      "edited_source_id",
      "regenerating_source_id",
      "assistant_message_id",
      "from_part_id",
      "to_part_id",
      "workflow_execution_workflow_id",
    );
    fs.writeFileSync(policyPath, JSON.stringify(policy));

    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        "const parentId: string = 'msg';",
        "const continuationSourceId: string = 'msg';",
        "const editedSourceId: string = 'msg';",
        "const regeneratingSourceId: string = 'msg';",
        "const assistantMessageId: string = 'msg';",
        "const fromPartId: string = 'part';",
        "const toPartId: string = 'part';",
        "const workflowExecutionWorkflowId: string = 'workflow';",
        "void parentId;",
        "void continuationSourceId;",
        "void editedSourceId;",
        "void regeneratingSourceId;",
        "void assistantMessageId;",
        "void fromPartId;",
        "void toPartId;",
        "void workflowExecutionWorkflowId;",
      ].join("\n"),
    );

    // parentId, continuationSourceId etc. are registered (in snake_case) in
    // semantic-types.json, so they do not trigger SEMTYP001 (unclassified primitive identifier)
    expect(runCheck(root)).toEqual([]);
  });

  it("enforces frontend-only always families outside migrated domains", () => {
    const policyPath = path.join(root, "config/policy/semantic-types.json");
    const policy = JSON.parse(fs.readFileSync(policyPath, "utf8"));
    policy.identifiers.push(
      semanticTestIdentifier({
        category: "cookie_name",
        runtime: "string",
        generate_frontend_brand: true,
        names: ["cookie_name"],
        matchers: [{ kind: "suffix", value: "CookieName", require_longer_than: 10 }],
        typescript_type: "CookieName",
        enforcement_scope: ["frontend"],
        frontend_enforcement: "always",
      }),
      semanticTestIdentifier({
        category: "client_attachment",
        runtime: "string",
        generate_frontend_brand: true,
        names: ["client_id"],
        matchers: [{ kind: "suffix", value: "ClientId", require_longer_than: 8 }],
        typescript_type: "ClientAttachmentId",
        enforcement_scope: ["frontend"],
        frontend_enforcement: "always",
      }),
    );
    fs.writeFileSync(policyPath, JSON.stringify(policy));
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        "const authCookieName: string = 'csrf';",
        "const clientId: string = 'client-1';",
        "void authCookieName;",
        "void clientId;",
      ].join("\n"),
    );

    expect(runCheck(root).map((issue) => issue.message)).toEqual([
      'SEMTYP002: "authCookieName" must use CookieName, found string',
      'SEMTYP002: "clientId" must use ClientAttachmentId, found string',
    ]);
  });

  it("accepts generated frontend-only semantic types", () => {
    const policyPath = path.join(root, "config/policy/semantic-types.json");
    const policy = JSON.parse(fs.readFileSync(policyPath, "utf8"));
    policy.identifiers.push(
      semanticTestIdentifier({
        category: "cookie_value",
        runtime: "string",
        generate_frontend_brand: true,
        names: ["cookie_value"],
        matchers: [{ kind: "suffix", value: "CookieValue", require_longer_than: 11 }],
        typescript_type: "CookieValue",
        enforcement_scope: ["frontend"],
        frontend_enforcement: "always",
      }),
    );
    fs.writeFileSync(policyPath, JSON.stringify(policy));
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        "declare const brand: unique symbol;",
        "type CookieValue = string & { readonly [brand]: 'CookieValue' };",
        "declare function trustedCookieValue(value: string): CookieValue;",
        "const csrfCookieValue: CookieValue = trustedCookieValue('csrf');",
        "void csrfCookieValue;",
      ].join("\n"),
    );

    expect(runCheck(root)).toEqual([]);
  });

  it("keeps backend-only scoped families out of frontend candidates", () => {
    const policyPath = path.join(root, "config/policy/semantic-types.json");
    const policy = JSON.parse(fs.readFileSync(policyPath, "utf8"));
    policy.identifiers.push(
      semanticTestIdentifier({
        category: "backend_reference",
        runtime: "string",
        generate_frontend_brand: false,
        names: ["reference_key"],
        matchers: [{ kind: "suffix", value: "ReferenceKey", require_longer_than: 12 }],
        typescript_type: "ReferenceKey",
        enforcement_scope: ["backend"],
      }),
    );
    fs.writeFileSync(policyPath, JSON.stringify(policy));
    fs.writeFileSync(path.join(root, "frontend/src/sample.ts"), "const mediaReferenceKey: string = 'ref';\n");

    expect(runCheck(root)).toEqual([]);
  });
});
