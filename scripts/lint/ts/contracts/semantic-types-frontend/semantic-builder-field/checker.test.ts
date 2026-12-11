import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { checkFrontendUsage } from "../check-semantic-types-frontend";
import { setupTestRoot, teardownTestRoot } from "../test-helpers";
import { checkSemanticBuilderFieldCompatibility, isChatSemanticBuilderTestSource } from "./checker";

const GENERATED_TYPES_SOURCE = [
  "declare const semanticBrand: unique symbol;",
  'export type SessionId = string & { readonly [semanticBrand]: "SessionId" };',
  'export type MessageId = string & { readonly [semanticBrand]: "MessageId" };',
  "export declare function buildSessionId(value: string): SessionId;",
  "export declare function buildMessageId(value: string): MessageId;",
].join("\n");

const temporaryRoots: string[] = [];

const writeGeneratedTypes = (root: string): string => {
  const file = path.join(root, "frontend/src/types/semantic-types.gen.ts");
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, GENERATED_TYPES_SOURCE);
  return file;
};

const sourceFileWithProgram = (root: string, source: string): { file: ts.SourceFile; checker: ts.TypeChecker } => {
  const generatedTypes = writeGeneratedTypes(root);
  const fileName = path.join(root, "frontend/src/features/chat/fixture.test.ts");
  fs.mkdirSync(path.dirname(fileName), { recursive: true });
  fs.writeFileSync(fileName, source);
  const program = ts.createProgram([fileName, generatedTypes], {
    noLib: true,
    strict: true,
    module: ts.ModuleKind.ESNext,
    moduleResolution: ts.ModuleResolutionKind.NodeJs,
  });
  const file = program.getSourceFile(fileName);
  if (!file) throw new Error("fixture source file was not created");
  return { file, checker: program.getTypeChecker() };
};

describe("semantic builder field checker", () => {
  let root: string;

  beforeEach(() => {
    root = setupTestRoot();
    temporaryRoots.push(root);
  });

  afterEach(() => {
    for (const temporaryRoot of temporaryRoots.splice(0)) teardownTestRoot(temporaryRoot);
  });

  it("accepts compatible property and standalone call contextual types", () => {
    const { file, checker } = sourceFileWithProgram(
      root,
      [
        'import { buildSessionId, type SessionId } from "../../types/semantic-types.gen";',
        "type Fields = { sessionId: SessionId };",
        "declare function acceptFields(fields: Fields): void;",
        "declare function acceptSessionId(value: SessionId): void;",
        'acceptFields({ sessionId: buildSessionId("ok") });',
        'acceptSessionId(buildSessionId("ok"));',
      ].join("\n"),
    );

    expect(checkSemanticBuilderFieldCompatibility(file, checker, root)).toEqual([]);
  });

  it("reports fixed SEMTYP002 diagnostics for property and standalone call mismatches", () => {
    const { file, checker } = sourceFileWithProgram(
      root,
      [
        'import { buildMessageId, type SessionId } from "../../types/semantic-types.gen";',
        "type Fields = { sessionId: SessionId };",
        "declare function acceptFields(fields: Fields): void;",
        "declare function acceptSessionId(value: SessionId): void;",
        'acceptFields({ sessionId: buildMessageId("wrong") });',
        'acceptSessionId(buildMessageId("wrong"));',
      ].join("\n"),
    );
    expect(checkSemanticBuilderFieldCompatibility(file, checker, root)).toEqual([
      {
        file: "frontend/src/features/chat/fixture.test.ts",
        line: 5,
        column: 16,
        message: "SEMTYP002: sessionId expects SessionId, but buildMessageId returns MessageId",
      },
      {
        file: "frontend/src/features/chat/fixture.test.ts",
        line: 5,
        column: 27,
        message: "SEMTYP002: buildMessageId returns MessageId, but the surrounding boundary expects SessionId",
      },
      {
        file: "frontend/src/features/chat/fixture.test.ts",
        line: 6,
        column: 17,
        message: "SEMTYP002: buildMessageId returns MessageId, but the surrounding boundary expects SessionId",
      },
    ]);
  });

  it("strips assertions, ignores non-build calls, and rejects untrusted same-shaped brands", () => {
    const { file, checker } = sourceFileWithProgram(
      root,
      [
        'import { buildMessageId } from "../../types/semantic-types.gen";',
        'type SessionId = string & { readonly localBrand: "SessionId" };',
        'declare function acceptGenerated(value: import("../../types/semantic-types.gen").SessionId): void;',
        "declare function acceptLocal(value: SessionId): void;",
        "declare function buildLocalSessionId(value: string): SessionId;",
        'declare function makeMessageId(value: string): import("../../types/semantic-types.gen").MessageId;',
        'acceptGenerated(buildMessageId("wrong") as import("../../types/semantic-types.gen").MessageId);',
        'acceptGenerated(makeMessageId("wrong"));',
        'acceptLocal(buildLocalSessionId("local"));',
      ].join("\n"),
    );

    expect(checkSemanticBuilderFieldCompatibility(file, checker, root)).toEqual([]);
  });

  it("does not flag non-semantic or assignable contextual types", () => {
    const { file, checker } = sourceFileWithProgram(
      root,
      [
        'import { buildMessageId, buildSessionId, type MessageId, type SessionId } from "../../types/semantic-types.gen";',
        "declare function acceptText(value: string): void;",
        "declare function acceptEither(value: SessionId | MessageId): void;",
        "declare function buildText(value: string): string;",
        'acceptText(buildText("text"));',
        'acceptEither(buildSessionId("session"));',
        'acceptEither(buildMessageId("message"));',
      ].join("\n"),
    );

    expect(checkSemanticBuilderFieldCompatibility(file, checker, root)).toEqual([]);
  });

  it("is mutation-sensitive when a mismatched builder return type changes", () => {
    const source = [
      'import { buildMessageId, type SessionId } from "../../types/semantic-types.gen";',
      "declare function accept(value: SessionId): void;",
      'accept(buildMessageId("wrong"));',
    ].join("\n");
    const first = sourceFileWithProgram(root, source);
    expect(checkSemanticBuilderFieldCompatibility(first.file, first.checker, root)).toHaveLength(1);

    const fixed = source.replace("buildMessageId", "buildSessionId");
    const second = sourceFileWithProgram(root, fixed);
    expect(checkSemanticBuilderFieldCompatibility(second.file, second.checker, root)).toEqual([]);
  });

  it("keeps the chat test target equivalent to the legacy pattern", () => {
    const chat = path.join(root, "frontend/src/features/chat");
    expect(isChatSemanticBuilderTestSource(path.join(chat, "field.test.ts"), root)).toBe(true);
    expect(isChatSemanticBuilderTestSource(path.join(chat, "field.spec.tsx"), root)).toBe(true);
    expect(isChatSemanticBuilderTestSource(path.join(chat, "__tests__/field.d.ts"), root)).toBe(true);
    expect(isChatSemanticBuilderTestSource(path.join(chat, "__fixtures__/field.ts"), root)).toBe(false);
    expect(isChatSemanticBuilderTestSource(path.join(chat, "__fixtures__/field.test.ts"), root)).toBe(true);
    expect(isChatSemanticBuilderTestSource(path.join(chat, "field.ts"), root)).toBe(false);
    expect(isChatSemanticBuilderTestSource(path.join(root, "frontend/src/features/other/field.test.ts"), root)).toBe(
      false,
    );
    expect(isChatSemanticBuilderTestSource(path.join(chat, "field.test.js"), root)).toBe(true);
  });

  it("runs builder-field checks through the shared frontend lint program", () => {
    writeGeneratedTypes(root);
    const file = path.join(root, "frontend/src/features/chat/contract.test.ts");
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(
      file,
      [
        'import { buildMessageId, type SessionId } from "../../types/semantic-types.gen";',
        "declare function accept(value: SessionId): void;",
        'accept(buildMessageId("wrong"));',
      ].join("\n"),
    );

    expect(checkFrontendUsage(root)).toEqual([
      {
        file: "frontend/src/features/chat/contract.test.ts",
        line: 3,
        column: 8,
        message: "SEMTYP002: buildMessageId returns MessageId, but the surrounding boundary expects SessionId",
      },
    ]);
  });
});
