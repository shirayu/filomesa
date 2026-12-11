import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-domain-model-spread";

describe("check-domain-model-spread", () => {
  let testDir: string;
  let chatDir: string;

  beforeEach(() => {
    testDir = fs.mkdtempSync(path.join(os.tmpdir(), "domain-model-spread-"));
    chatDir = path.join(testDir, "frontend", "src", "features", "chat");
    fs.mkdirSync(chatDir, { recursive: true });
  });

  afterEach(() => {
    fs.rmSync(testDir, { recursive: true, force: true });
  });

  it("reports Message spread that changes contextual fields", () => {
    fs.writeFileSync(
      path.join(chatDir, "bad.ts"),
      `
import type { Message } from "@/types/chat";

const buildBad = (message: Message, newParts: Message["parts"]): Message => ({
  ...message,
  id: null,
  parts: newParts,
});
`,
      "utf8",
    );

    const issues = runCheck(testDir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("whitelist builder");
    expect(issues[0]?.message).toContain("id, parts");
  });

  it("reports ChatSession spread that changes contextual fields", () => {
    fs.writeFileSync(
      path.join(chatDir, "bad-session.ts"),
      `
import type { ChatSession } from "@/types/chat";

const buildBad = (session: ChatSession): ChatSession => ({
  ...session,
  created_at: "2026-01-01T00:00:00Z",
  parent_chat_message_id: "message-1",
});
`,
      "utf8",
    );

    const issues = runCheck(testDir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("created_at, parent_chat_message_id");
  });

  it("reports property access domain spreads", () => {
    fs.writeFileSync(
      path.join(chatDir, "bad-property-access.ts"),
      `
const buildBad = (props: { message: { id: string | null; parts: unknown[] } }) => ({
  ...props.message,
  id: null,
});
`,
      "utf8",
    );

    const issues = runCheck(testDir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("id");
  });

  it("allows domain spreads that do not change context fields", () => {
    fs.writeFileSync(
      path.join(chatDir, "ok-non-context.ts"),
      `
import type { ChatSession } from "@/types/chat";

const rename = (session: ChatSession): ChatSession => ({
  ...session,
  title: "Renamed",
});
`,
      "utf8",
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("allows dedicated builder calls", () => {
    fs.writeFileSync(
      path.join(chatDir, "ok.ts"),
      `
import type { Message } from "@/types/chat";
import { buildEditedSiblingMessage } from "./useChatMessageActionsUtils";

const buildOk = (message: Message): Message => buildEditedSiblingMessage(message, "new", []);
`,
      "utf8",
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("allows same-context clones with a reasoned allow comment", () => {
    fs.writeFileSync(
      path.join(chatDir, "allowed.ts"),
      `
import type { Message } from "@/types/chat";

const project = (message: Message): Message =>
  // lint: domain-spread-allow - same-context display projection
  ({
    ...message,
    parts: message.parts,
  });
`,
      "utf8",
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("allows reasoned allow comments in the preceding context window", () => {
    fs.writeFileSync(
      path.join(chatDir, "allowed-window.ts"),
      `
import type { Message } from "@/types/chat";

const project = (message: Message): Message => {
  // lint: domain-spread-allow - same-context test projection
  const keepCommentNearObject = true;
  void keepCommentNearObject;
  return ({
    ...message,
    parts: message.parts,
  });
};
`,
      "utf8",
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("rejects allow comments without a reason", () => {
    fs.writeFileSync(
      path.join(chatDir, "bad-allow.ts"),
      `
import type { Message } from "@/types/chat";

const project = (message: Message): Message =>
  // lint: domain-spread-allow -
  ({
    ...message,
    parts: message.parts,
  });
`,
      "utf8",
    );

    expect(runCheck(testDir)).toHaveLength(1);
  });

  it("excludes test files from the initial strict scope", () => {
    fs.writeFileSync(
      path.join(chatDir, "fixture.test.ts"),
      `
import type { Message } from "@/types/chat";

const clone = (message: Message): Message => ({
  ...message,
  id: null,
  parts: [],
});
`,
      "utf8",
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("excludes test helper directories from the initial strict scope", () => {
    const helperDir = path.join(chatDir, "test-utils");
    fs.mkdirSync(helperDir, { recursive: true });
    fs.writeFileSync(
      path.join(helperDir, "fixture.ts"),
      `
import type { Message } from "@/types/chat";

const clone = (message: Message): Message => ({
  ...message,
  id: null,
  parts: [],
});
`,
      "utf8",
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });
});
