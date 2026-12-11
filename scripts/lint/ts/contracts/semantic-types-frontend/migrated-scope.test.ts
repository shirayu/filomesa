import fs from "node:fs";
import path from "node:path";
import { checkFrontendUsage } from "./check-semantic-types-frontend";
import { setupTestRoot, teardownTestRoot } from "./test-helpers";

describe("semantic identifier frontend scanner: migrated domain scope", () => {
  let root: string;

  beforeEach(() => {
    root = setupTestRoot();
  });

  afterEach(() => {
    teardownTestRoot(root);
  });

  it("accepts semantic aliases and exempt boundary IDs in the migrated slice", () => {
    fs.mkdirSync(path.join(root, "frontend/src/features/chat/execution-history"), { recursive: true });
    fs.writeFileSync(
      path.join(root, "frontend/src/features/chat/execution-history/sample.ts"),
      [
        "declare const brand: unique symbol;",
        "type SessionId = string & { readonly [brand]: 'SessionId' };",
        "type Alias = SessionId;",
        "interface Model {",
        "  sessionId?: Alias;",
        "  sessionIds: SessionId[];",
        "}",
        "// lint: primitive-type-exempt - DOM element identifier",
        "const elementId: string = 'dom';",
        "void elementId;",
      ].join("\n"),
    );

    expect(checkFrontendUsage(root)).toEqual([]);
  });

  it("rejects primitive inferred and destructured domain IDs in the migrated slice", () => {
    fs.mkdirSync(path.join(root, "frontend/src/features/chat/execution-history"), { recursive: true });
    fs.writeFileSync(
      path.join(root, "frontend/src/features/chat/execution-history/sample.ts"),
      [
        "const transport = { chat_id: 'bad', messageId: 'bad' };",
        "const { messageId } = transport;",
        "consume(transport.chat_id);",
        "declare function consume(value: string): void;",
        "void messageId;",
      ].join("\n"),
    );

    const codes = checkFrontendUsage(root).map((issue) => issue.message.slice(0, 9));
    expect(codes).toEqual(["SEMTYP002", "SEMTYP002", "SEMTYP002"]);
  });

  it("enforces exact file entries without migrating same-prefix siblings", () => {
    fs.mkdirSync(path.join(root, "frontend/src/hooks"), { recursive: true });
    fs.writeFileSync(
      path.join(root, "frontend/src/hooks/useTempChatSaveAction.tsx"),
      "export type TempChatSaveResult = { status: 'saved'; sessionId: string };\n",
    );
    fs.writeFileSync(
      path.join(root, "frontend/src/hooks/useTempChatSaveAction.extra.tsx"),
      "export type TempChatSaveResult = { status: 'saved'; sessionId: string };\n",
    );

    const messages = checkFrontendUsage(root).map((issue) => issue.message);

    expect(messages.filter((message) => message.startsWith("SEMTYP002"))).toHaveLength(1);
  });

  it("accepts parser-branded values in the migrated slice", () => {
    fs.mkdirSync(path.join(root, "frontend/src/features/chat/execution-history"), { recursive: true });
    fs.writeFileSync(
      path.join(root, "frontend/src/features/chat/execution-history/sample.ts"),
      [
        "declare const brand: unique symbol;",
        "type SessionId = string & { readonly [brand]: 'SessionId' };",
        "declare function parseSessionId(value: string): SessionId;",
        "const transport = { chat_id: parseSessionId('00000000-0000-4000-8000-000000000001') };",
        "void transport;",
      ].join("\n"),
    );

    expect(checkFrontendUsage(root)).toEqual([]);
  });

  it("keeps the route param boundary exemption scoped to immediate parser conversion", () => {
    fs.mkdirSync(path.join(root, "frontend/src/features/chat/facade"), { recursive: true });
    fs.writeFileSync(
      path.join(root, "frontend/src/features/chat/facade/sample.ts"),
      [
        "declare const brand: unique symbol;",
        "type SessionId = string & { readonly [brand]: 'SessionId' };",
        "declare function useParams<T>(): T;",
        "declare function parseSessionId(value: string): SessionId;",
        "export const useSampleState = () => {",
        "  // lint: primitive-type-exempt - route param boundary, parsed immediately below",
        "  const { id: rawSessionId } = useParams<{ id: string }>();",
        "  const sessionId = rawSessionId ? parseSessionId(rawSessionId) : undefined;",
        "  return sessionId;",
        "};",
      ].join("\n"),
    );

    expect(checkFrontendUsage(root)).toEqual([]);
  });

  it("validates reasoned declaration exemptions", () => {
    fs.mkdirSync(path.join(root, "frontend/src/features/chat/execution-history"), { recursive: true });
    fs.writeFileSync(
      path.join(root, "frontend/src/features/chat/execution-history/sample.ts"),
      [
        "// lint: primitive-type-exempt - external wire identifier",
        "const sessionId: string = 'wire';",
        "",
        "// lint: primitive-type-exempt - ",
        "const messageId: string = 'bad';",
        "void sessionId;",
        "void messageId;",
      ].join("\n"),
    );

    const messages = checkFrontendUsage(root).map((issue) => issue.message);
    expect(messages.some((message) => message.startsWith("SEMTYP002"))).toBe(true);
    expect(messages).toContain("SEMTYP004: reason is missing, too short, or contains a placeholder term");
  });

  it("accepts reasoned transport exemptions outside the migrated domain scope", () => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        "// lint: primitive-type-exempt - client-side local upload identifier",
        "const uploadId: string = 'upload';",
        "void uploadId;",
      ].join("\n"),
    );

    expect(checkFrontendUsage(root)).toEqual([]);
  });

  it("accepts reasoned transport exemptions inside the migrated domain scope", () => {
    fs.mkdirSync(path.join(root, "frontend/src/features/chat/execution-history"), { recursive: true });
    fs.writeFileSync(
      path.join(root, "frontend/src/features/chat/execution-history/sample.ts"),
      [
        "// lint: primitive-type-exempt - client-side local upload identifier",
        "const uploadId: string = 'upload';",
        "void uploadId;",
      ].join("\n"),
    );

    expect(checkFrontendUsage(root)).toEqual([]);
  });

  it("does not allow exemptions to bypass domain type mismatches in the migrated scope", () => {
    fs.mkdirSync(path.join(root, "frontend/src/features/chat/execution-history"), { recursive: true });
    fs.writeFileSync(
      path.join(root, "frontend/src/features/chat/execution-history/sample.ts"),
      [
        "type Primitive = string;",
        "interface Model {",
        "  // lint: primitive-type-exempt - legacy session transport boundary",
        "  sessionId?: Primitive;",
        "  // lint: primitive-type-exempt - legacy message transport boundary",
        "  messageId: Primitive[];",
        "}",
      ].join("\n"),
    );

    const messages = checkFrontendUsage(root).map((issue) => issue.message);
    expect(messages.filter((message) => message.startsWith("SEMTYP002"))).toHaveLength(2);
    expect(messages.filter((message) => message.startsWith("SEMTYP004"))).toHaveLength(2);
  });

  it("applies one reasoned exemption to function parameters in one declaration", () => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        "// lint: primitive-type-exempt - client-side replacement callback identifier",
        "const replaceIds = (oldId: string, newId: string): void => {};",
        "void replaceIds;",
      ].join("\n"),
    );

    expect(checkFrontendUsage(root)).toEqual([]);
  });

  it("applies an outer declaration exemption to inline type properties", () => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        "// lint: primitive-type-exempt - external workflow execution record identifier",
        "const readEntry = <T extends { record: { execution_id: string } }>(entry: T): string =>",
        "  entry.record.execution_id;",
        "void readEntry;",
      ].join("\n"),
    );

    expect(checkFrontendUsage(root)).toEqual([]);
  });

  it("rejects unnecessary domain exemptions outside the migrated domain scope", () => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        "// lint: primitive-type-exempt - unnecessary semantic identifier exemption",
        "const sessionId: string = 'session';",
        "void sessionId;",
      ].join("\n"),
    );

    expect(checkFrontendUsage(root).map((issue) => issue.message)).toEqual([
      "SEMTYP004: exemption is unused or misplaced",
    ]);
  });

  it("rejects exemptions for nonprimitive semantic identifier containers", () => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        "declare const brand: unique symbol;",
        "type SessionId = string & { readonly [brand]: 'SessionId' };",
        "// lint: primitive-type-exempt - unnecessary typed identifier exemption",
        "const sessionIds: SessionId[] = [];",
        "void sessionIds;",
      ].join("\n"),
    );

    expect(checkFrontendUsage(root).map((issue) => issue.message)).toEqual([
      "SEMTYP004: exemption is unused or misplaced",
    ]);
  });
});
