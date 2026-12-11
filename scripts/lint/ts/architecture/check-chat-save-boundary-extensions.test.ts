import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-chat-save-boundary-extensions";

describe("check-chat-save-boundary-extensions", () => {
  let testDir: string;
  let chatDir: string;

  const writeChatFile = (relativePath: string, content: string) => {
    const file = path.join(chatDir, relativePath);
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, content, "utf8");
  };

  beforeEach(() => {
    testDir = fs.mkdtempSync(path.join(os.tmpdir(), "chat-save-boundary-extensions-"));
    chatDir = path.join(testDir, "frontend", "src", "features", "chat");
    fs.mkdirSync(chatDir, { recursive: true });
  });

  afterEach(() => {
    fs.rmSync(testDir, { recursive: true, force: true });
  });

  it("reports saveable message selectors that ignore stream buffers", () => {
    writeChatFile(
      "hooks/useChatState.ts",
      `
export const useChatState = ({ chatTree }) => {
  const saveableMessages = useMemo(() => flattenChatTree(chatTree), [chatTree]);
  return { allMessages: saveableMessages };
};
`,
    );

    const issues = runCheck(testDir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("stream buffers are saved");
  });

  it("allows saveable message selectors that include stream buffers", () => {
    writeChatFile(
      "hooks/useChatState.ts",
      `
export const useChatState = ({ chatTree, streamBuffers }) => {
  const saveableMessages = useMemo(() => selectSaveableMessages(chatTree, streamBuffers), [chatTree, streamBuffers]);
  return { allMessages: saveableMessages };
};
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("reports stream metadata handlers that ignore persisted_chat_message", () => {
    writeChatFile(
      "hooks/useChatStreaming.loop.chunk.ts",
      `
export function applyProcessedChunk(result, accumulatedData) {
  if (result.persisted_message !== undefined) {
    accumulatedData.persisted_message = result.persisted_message;
  }
}
`,
    );

    const issues = runCheck(testDir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("persisted_chat_message");
  });

  it("allows stream metadata handlers that carry canonical persisted messages", () => {
    writeChatFile(
      "hooks/useChatStreaming.loop.chunk.ts",
      `
export function applyProcessedChunk(result, accumulatedData) {
  if (result.persisted_chat_message !== undefined) {
    accumulatedData.persisted_chat_message = result.persisted_chat_message;
  }
  if (result.persisted_message !== undefined) {
    accumulatedData.persisted_message = result.persisted_message;
  }
}
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("reports assistant edit continuation calls that pass provider-only edited content", () => {
    writeChatFile(
      "messages/hooks/useMessageEditSaveActions.ts",
      `
export async function saveEditAndSubmit({ onContinue, editedContent, signal }) {
  await onContinue({
    messageId: "source",
    editedContent,
    deleteSourceAfterContinue: true,
    signal,
  });
}
`,
    );

    const issues = runCheck(testDir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("editedContent: undefined");
  });

  it("allows assistant edit continuation calls after the edited source is saved", () => {
    writeChatFile(
      "messages/hooks/useMessageEditSaveActions.ts",
      `
export async function saveEditAndSubmit({ onEditMessage, onContinue, editingMessage, signal }) {
  const result = await onEditMessage({ source: editingMessage, action: "save" });
  await onContinue({
    messageId: result.messageId,
    sourceMessage: result.message,
    editedContent: undefined,
    deleteSourceAfterContinue: false,
    signal,
  });
}
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });
});
