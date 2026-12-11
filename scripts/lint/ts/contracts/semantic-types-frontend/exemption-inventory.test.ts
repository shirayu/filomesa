import fs from "node:fs";
import path from "node:path";
import { collectFrontendExemptionInventory } from "./check-semantic-types-frontend";
import { setupTestRoot, teardownTestRoot } from "./test-helpers";

describe("semantic identifier frontend scanner: exemption inventory", () => {
  let root: string;

  beforeEach(() => {
    root = setupTestRoot();
  });

  afterEach(() => {
    teardownTestRoot(root);
  });

  it("collects frontend exemption inventory metadata", () => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        "// lint: primitive-type-exempt - wire callback input",
        "const updateMessageId = (messageId: string): void => {};",
        "void updateMessageId;",
      ].join("\n"),
    );

    expect(collectFrontendExemptionInventory(root)).toEqual([
      {
        classification: "domain",
        declarationKind: "parameter",
        file: "frontend/src/sample.ts",
        language: "typescript",
        line: 1,
        module: "frontend/src",
        name: "messageId",
        reason: "wire callback input",
        reasonValid: true,
        resolvedType: "string",
      },
      {
        classification: "transport",
        declarationKind: "variable",
        file: "frontend/src/sample.ts",
        language: "typescript",
        line: 1,
        module: "frontend/src",
        name: "updateMessageId",
        reason: "wire callback input",
        reasonValid: true,
        resolvedType: "(messageId: string) => void",
      },
    ]);
  });

  it("keeps invalid exemption reasons visible in frontend inventory", () => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      ["// lint: primitive-type-exempt - TODO", "const uploadId: string = 'upload';", "void uploadId;"].join("\n"),
    );

    expect(collectFrontendExemptionInventory(root)[0]).toMatchObject({
      name: "uploadId",
      reason: "TODO",
      reasonValid: false,
    });
  });

  it("collects exempt object literal property assignments as property-kind inventory items", () => {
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

    expect(collectFrontendExemptionInventory(root)).toEqual([
      {
        classification: "transport",
        declarationKind: "property",
        file: "frontend/src/sample.ts",
        language: "typescript",
        line: 2,
        module: "frontend/src",
        name: "tenantId",
        reason: "local UI list key, not a domain identifier",
        reasonValid: true,
        resolvedType: "string",
      },
    ]);
  });

  it("records the route parameter boundary pattern as one destructured route field and one raw local", () => {
    fs.mkdirSync(path.join(root, "frontend/src/features/chat/facade"), { recursive: true });
    fs.writeFileSync(
      path.join(root, "frontend/src/features/chat/facade/sample.ts"),
      [
        "declare function useParams<T>(): T;",
        "declare function parseSessionId(value: string): unknown;",
        "// lint: primitive-type-exempt - route param boundary, parsed immediately below",
        "const { id: rawSessionId } = useParams<{ id: string }>();",
        "const sessionId = rawSessionId ? parseSessionId(rawSessionId) : undefined;",
        "void sessionId;",
      ].join("\n"),
    );

    expect(collectFrontendExemptionInventory(root)).toEqual([
      {
        classification: "false_positive",
        declarationKind: "property",
        file: "frontend/src/features/chat/facade/sample.ts",
        language: "typescript",
        line: 3,
        module: "frontend/src/features/chat/facade",
        name: "id",
        reason: "route param boundary, parsed immediately below",
        reasonValid: true,
        resolvedType: "string",
      },
      {
        classification: "transport",
        declarationKind: "variable",
        file: "frontend/src/features/chat/facade/sample.ts",
        language: "typescript",
        line: 3,
        module: "frontend/src/features/chat/facade",
        name: "rawSessionId",
        reason: "route param boundary, parsed immediately below",
        reasonValid: true,
        resolvedType: "string",
      },
    ]);
  });
});
