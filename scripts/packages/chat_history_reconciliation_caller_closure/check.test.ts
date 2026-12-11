import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { runCheck } from "./check";
import type { CallerClosureRow } from "./inventory";

const temporaryDirectories: string[] = [];

const createProject = (files: Record<string, string>) => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "chat-reconciliation-caller-closure-"));
  for (const [relativePath, source] of Object.entries(files)) {
    const filePath = path.join(root, relativePath);
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, source, "utf8");
  }
  temporaryDirectories.push(root);
  return root;
};

const rowFor = (file: string): CallerClosureRow => ({
  id: "T-01",
  file,
  consumer: "test consumer",
  requiresExactAcceptancePort: true,
});

describe("check-chat-history-reconciliation-caller-closure", () => {
  afterEach(() => {
    for (const directory of temporaryDirectories) fs.rmSync(directory, { recursive: true, force: true });
    temporaryDirectories.length = 0;
  });

  it("passes when the scanned port caller exactly matches the inventory", () => {
    const file = "frontend/src/features/chat/facade/someOwner.ts";
    const root = createProject({
      [file]: `
import { commitExactAcceptedApplyRevision } from "@/features/chat/sessions/chatSaveCoordinator";
export const commit = (context: unknown, identity: unknown) => commitExactAcceptedApplyRevision(context, identity);
`,
    });
    expect(runCheck(root, [rowFor(file)])).toEqual([]);
  });

  it("flags a port caller with no inventory row (unknown caller)", () => {
    const file = "frontend/src/features/chat/facade/newOwner.ts";
    const root = createProject({
      [file]: `
import { commitExactAcceptedApplyRevision } from "@/features/chat/sessions/chatSaveCoordinator";
export const commit = (context: unknown, identity: unknown) => commitExactAcceptedApplyRevision(context, identity);
`,
    });
    const issues = runCheck(root, []);
    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("Unknown accepted-apply caller");
  });

  it("flags an inventory row whose file no longer imports the exact-acceptance port (stale expectation)", () => {
    const file = "frontend/src/features/chat/facade/driftedOwner.ts";
    const root = createProject({
      [file]: "export const noop = () => undefined;",
    });
    const issues = runCheck(root, [rowFor(file)]);
    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("no longer imports commitExactAcceptedApplyRevision");
  });

  it("flags a file that imports the raw commitAcceptedApplyRevision accessor directly (port bypass)", () => {
    const file = "frontend/src/features/chat/facade/bypassOwner.ts";
    const root = createProject({
      [file]: `
import { commitAcceptedApplyRevision } from "@/features/chat/sessions/chatSaveCoordinator";
export const commit = (sessionId: unknown, revision: unknown) => commitAcceptedApplyRevision(sessionId, revision);
`,
    });
    const issues = runCheck(root, []);
    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("imports commitAcceptedApplyRevision directly");
  });

  it("flags duplicate inventory rows for the same file", () => {
    const file = "frontend/src/features/chat/facade/someOwner.ts";
    const root = createProject({
      [file]: `
import { commitExactAcceptedApplyRevision } from "@/features/chat/sessions/chatSaveCoordinator";
export const commit = (context: unknown, identity: unknown) => commitExactAcceptedApplyRevision(context, identity);
`,
    });
    const issues = runCheck(root, [rowFor(file), rowFor(file)]);
    expect(issues.some((issue) => issue.message.includes("Duplicate accepted-apply caller inventory row"))).toBe(true);
  });

  it("does not flag the port's own owner file (chatSaveCoordinator.ts) for importing the raw accessor internally", () => {
    const root = createProject({
      "frontend/src/features/chat/sessions/chatSaveCoordinator.ts": `
export const commitAcceptedApplyRevision = (sessionId: unknown, revision: unknown) => undefined;
export const commitExactAcceptedApplyRevision = (context: unknown, identity: unknown) => undefined;
`,
    });
    expect(runCheck(root, [])).toEqual([]);
  });

  it("flags the render-driven sync entrypoint if it starts importing an accepted-apply accessor directly", () => {
    const file = "frontend/src/features/chat/facade/useChatPageEffects.sessionHistory.ts";
    const root = createProject({
      [file]: `
import { commitAcceptedApplyRevision } from "@/features/chat/sessions/chatSaveCoordinator";
export const commit = (sessionId: unknown, revision: unknown) => commitAcceptedApplyRevision(sessionId, revision);
`,
    });
    const issues = runCheck(root, []);
    expect(issues.some((issue) => issue.message.includes("reaching the closed caller set only indirectly"))).toBe(true);
  });

  it("passes against the real production inventory (integration guard for the checker's own default wiring)", () => {
    expect(runCheck(process.cwd())).toEqual([]);
  });
});
