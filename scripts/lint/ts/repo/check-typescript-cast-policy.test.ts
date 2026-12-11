import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-typescript-cast-policy";

const roots: string[] = [];

const createFixture = (source: string, relativePath = "frontend/src/features/chat/fixture.test.ts"): string => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "typescript-cast-policy-"));
  roots.push(root);
  fs.writeFileSync(
    path.join(root, "tsconfig.json"),
    JSON.stringify({ compilerOptions: { strict: true, skipLibCheck: true } }),
  );
  const file = path.join(root, relativePath);
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, source);
  return root;
};

const writeHistoricalProof = (root: string): void => {
  const directory = path.join(root, "config/task-splits/cast-migration-baseline-retirement");
  fs.mkdirSync(directory, { recursive: true });
  fs.writeFileSync(
    path.join(directory, "acceptance-proof.json"),
    JSON.stringify({
      live_policy: [{ language: "typescript", migration_count: 1, migration_row_ids: ["typescript|stale"] }],
    }),
  );
};

afterEach(() => {
  for (const root of roots.splice(0)) fs.rmSync(root, { recursive: true, force: true });
});

describe("TypeScript cast policy entrypoint", () => {
  it("rejects a forbidden test assertion", () => {
    const root = createFixture("declare const value: unknown; export const mock = value as any;\n");

    expect(runCheck(root).map(({ message }) => message)).toContainEqual(
      expect.stringContaining("TypeScript policy rejects forbidden category"),
    );
  });

  it("rejects an unregistered double assertion even when a compiler API is present", () => {
    const root = createFixture(
      "import ts from 'typescript'; declare const value: unknown; export const mock = value as unknown as string; void ts.SyntaxKind;\n",
      "scripts/fixture.ts",
    );

    expect(runCheck(root).map(({ message }) => message)).toContainEqual(
      expect.stringContaining("unregistered TypeScript double assertion"),
    );
  });

  it("accepts live source when the assertion is an allowed boundary", () => {
    const root = createFixture(
      "declare const value: unknown; export const event = value as Event;\n",
      "scripts/fixture.ts",
    );

    expect(runCheck(root)).toEqual([]);
  });

  it("does not read historical acceptance proof data", () => {
    const root = createFixture(
      "declare const value: unknown; export const event = value as Event;\n",
      "scripts/fixture.ts",
    );
    writeHistoricalProof(root);

    expect(runCheck(root)).toEqual([]);
  });

  it("fails closed when the generated constructor registry is missing", () => {
    const root = createFixture(
      "declare const value: unknown; export const trustedSessionId = value as unknown as SessionId;\n",
      "frontend/src/types/semantic-types.gen.ts",
    );

    expect(runCheck(root).map(({ message }) => message)).toContainEqual(
      expect.stringContaining("unable to inspect live TypeScript source"),
    );
  });
});
