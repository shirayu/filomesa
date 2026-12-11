import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-chat-boundary-literals";

describe("check-chat-boundary-literals", () => {
  let testDir: string;
  let chatDir: string;

  const writeChatFile = (relativePath: string, content: string) => {
    const file = path.join(chatDir, relativePath);
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, content, "utf8");
  };

  beforeEach(() => {
    testDir = fs.mkdtempSync(path.join(os.tmpdir(), "chat-boundary-literals-"));
    chatDir = path.join(testDir, "frontend", "src", "features", "chat");
    fs.mkdirSync(chatDir, { recursive: true });
  });

  afterEach(() => {
    fs.rmSync(testDir, { recursive: true, force: true });
  });

  it("reports legacy sentinel literals in chat code", () => {
    writeChatFile("messages/bad.ts", `export const key = "__temp__";`);

    const issues = runCheck(testDir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("CHAT_BOUNDARY_KEYS");
  });

  it("reports namespaced boundary literals outside the boundary module", () => {
    writeChatFile("messages/bad.ts", `export const key = "chat-boundary:session:";`);

    const issues = runCheck(testDir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("chat boundary helpers");
  });

  it("allows boundary literals in the boundary module and its unit test", () => {
    writeChatFile("shared/chatBoundaryKey.ts", `export const key = "chat-boundary:temp";`);
    writeChatFile("shared/chatBoundaryKey.node.test.ts", `expect("chat-boundary:temp").toBe("chat-boundary:temp");`);

    expect(runCheck(testDir)).toHaveLength(0);
  });
});
