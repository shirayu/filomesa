import fs from "node:fs";
import path from "node:path";
import { buildReport } from "./audit-semantic-type-exemptions";
import { collectFrontendExternalCandidateInventory } from "./inventory";
import { setupTestRoot, teardownTestRoot } from "./test-helpers";

describe("semantic identifier frontend scanner: external candidate inventory", () => {
  let root: string;

  beforeEach(() => {
    root = setupTestRoot();
  });

  afterEach(() => {
    teardownTestRoot(root);
  });

  it("collects unregistered ID candidates classified as external via excluded_name_matchers", () => {
    const policyPath = path.join(root, "config/policy/semantic-types.json");
    const policy = JSON.parse(fs.readFileSync(policyPath, "utf8"));
    policy.excluded_name_matchers.push({ kind: "prefix", value: "external_" });
    fs.writeFileSync(policyPath, JSON.stringify(policy));
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        "const vendorPayloadId: string = 'payload';",
        "const externalModelId: string = 'model';",
        "void vendorPayloadId;",
        "void externalModelId;",
      ].join("\n"),
    );

    expect(collectFrontendExternalCandidateInventory(root)).toEqual([
      {
        declarationKind: "variable",
        file: "frontend/src/sample.ts",
        language: "typescript",
        line: 1,
        matchedExcludedMatcher: "partial_match:vendor",
        module: "frontend/src",
        name: "vendorPayloadId",
        resolvedType: "string",
      },
      {
        declarationKind: "variable",
        file: "frontend/src/sample.ts",
        language: "typescript",
        line: 2,
        matchedExcludedMatcher: "prefix:external_",
        module: "frontend/src",
        name: "externalModelId",
        resolvedType: "string",
      },
    ]);
  });

  it("does not list a function declaration whose name is excluded-token-shaped", () => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      ["const trustedVendorId = (value: string): string => value;", "void trustedVendorId;"].join("\n"),
    );

    expect(collectFrontendExternalCandidateInventory(root)).toEqual([]);
  });

  it("does not list a registered domain identifier whose name also contains an excluded token", () => {
    const policyPath = path.join(root, "config/policy/semantic-types.json");
    const policy = JSON.parse(fs.readFileSync(policyPath, "utf8"));
    policy.identifiers.push({
      category: "vendor_session",
      python_type: "VendorSessionId",
      runtime: "string",
      owner: "semantic type test fixture",
      parser: "test fixture boundary",
      boundaries: ["test"],
      generate_frontend_brand: true,
      names: ["vendor_session_id"],
      typescript_type: "VendorSessionId",
    });
    fs.writeFileSync(policyPath, JSON.stringify(policy));
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      ["const vendorSessionId = 'session';", "void vendorSessionId;"].join("\n"),
    );

    expect(collectFrontendExternalCandidateInventory(root)).toEqual([]);
  });

  it("includes externalCandidates in the audit report", () => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      ["const vendorPayloadId: string = 'payload';", "void vendorPayloadId;"].join("\n"),
    );

    const report = buildReport(root);

    expect(report.externalCandidates).toEqual([
      {
        declarationKind: "variable",
        file: "frontend/src/sample.ts",
        language: "typescript",
        line: 1,
        matchedExcludedMatcher: "partial_match:vendor",
        module: "frontend/src",
        name: "vendorPayloadId",
        resolvedType: "string",
      },
    ]);
    expect(report.externalCandidateSummary).toEqual({ byMatcher: { "partial_match:vendor": 1 }, total: 1 });
  });
});
