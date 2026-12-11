import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-persisted-action-save-proof";

describe("check-persisted-action-save-proof", () => {
  let testDir: string;
  let chatDir: string;

  const writeChatFile = (relativePath: string, content: string) => {
    const file = path.join(chatDir, relativePath);
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, content, "utf8");
  };

  beforeEach(() => {
    testDir = fs.mkdtempSync(path.join(os.tmpdir(), "persisted-action-save-proof-"));
    chatDir = path.join(testDir, "frontend", "src", "features", "chat");
    fs.mkdirSync(chatDir, { recursive: true });
  });

  afterEach(() => {
    fs.rmSync(testDir, { recursive: true, force: true });
  });

  it("reports saved factory calls outside the outcome owner and page adapter", () => {
    writeChatFile(
      "hooks/badOutcome.ts",
      `
import { createPersistedActionSavedResult } from "@/features/chat/hooks/useChatPersistedActionOutcome";

export const build = () => createPersistedActionSavedResult({
  requiredSteps: ["assistant-stream"],
  evidenceByStep: {},
});
`,
    );

    const issues = runCheck(testDir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("outcome owner");
  });

  it("allows saved factory calls only at the outcome owner", () => {
    writeChatFile(
      "hooks/useChatPersistedActionOutcome.ts",
      `
export const createPersistedActionSavedResult = () => ({ status: "saved", requiredSteps: [], evidenceByStep: {} });
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("allows stop proof owner calls to the saved factory", () => {
    writeChatFile(
      "hooks/useChatStopPersistedActionOutcome.ts",
      `
import { createPersistedActionSavedResult } from "@/features/chat/hooks/useChatPersistedActionOutcome";

export const build = () => createPersistedActionSavedResult({
  requiredSteps: ["abort-send-partial"],
  evidenceByStep: {},
});
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("reports saved factory calls at the page adapter", () => {
    writeChatFile(
      "facade/useChatPageHandlers.ts",
      `
import { createPersistedActionSavedResult } from "@/features/chat/hooks/useChatPersistedActionOutcome";

export const build = () => createPersistedActionSavedResult({
  requiredSteps: ["edit-save"],
  evidenceByStep: {},
});
`,
    );

    expect(runCheck(testDir)).toHaveLength(1);
  });

  it("reports direct persisted action saved literals outside the outcome owner", () => {
    writeChatFile(
      "hooks/badLiteral.ts",
      `
export const build = () => ({
  status: "saved",
  requiredSteps: ["assistant-stream"],
  evidenceByStep: {},
});
`,
    );

    const issues = runCheck(testDir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain('status: "saved"');
  });

  it("does not treat edit result saved literals as persisted action outcomes", () => {
    writeChatFile(
      "hooks/useChatMessageEditAction.ts",
      `
export const build = () => ({ status: "saved", messageId: "msg-1" });
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });
});
