import { beforeAll, describe, expect, it } from "vitest";
import { materializeTempImportMessages, parseChatImportFile } from "./chatImportParser";

// Polyfill File.prototype.text for test environment
beforeAll(() => {
  if (!File.prototype.text) {
    File.prototype.text = async function (this: File) {
      return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => {
          if (typeof reader.result !== "string") {
            reject(new TypeError("FileReader returned a non-text result"));
            return;
          }
          resolve(reader.result);
        };
        reader.onerror = reject;
        reader.readAsText(this);
      });
    };
  }
});

describe("parseChatImportFile: temp-chat exports (no saved session)", () => {
  it("accepts a temp-chat JSON export where session.id and session.user_id are null", async () => {
    const tempChatData = {
      export_info: { format_version: "5.0", exported_at: "2024-01-01T00:00:00.000Z" },
      session: {
        id: null,
        title: "Test Chat",
        user_id: null,
        created_at: "2024-01-01T00:00:00.000Z",
        last_activity: "2024-01-01T00:00:00.000Z",
        revision: 1,
      },
      messages: [
        {
          id: "33333333-3333-4333-8333-333333333333",
          role: "user",
          parts: [{ type: "text", text: "Hello" }],
          session_id: null,
          user_id: null,
          parent_chat_message_id: null,
          created_at: "2024-01-01T00:00:00.000Z",
        },
      ],
      workflow_execution_history: { entries: [], next_cursor: null },
    };
    const file = new File([JSON.stringify(tempChatData)], "chat-export.json", { type: "application/json" });

    const result = await parseChatImportFile(file);

    expect(result.session.id).toBeNull();
    expect(result.session.user_id).toBeNull();
    expect(result.session.title).toBe("Test Chat");
  });

  it("accepts a temp-chat TOML export where session.id/user_id keys are entirely absent", async () => {
    // smol-toml omits null-valued keys on serialize, so temp-chat TOML exports
    // (session.id/user_id are null) carry no id/user_id key at all, not `id = null`.
    const tempChatToml = `
[export_info]
format_version = "5.0"
exported_at = "2026-08-15T06:54:06.210Z"

[session]
title = "Temp Chat"
created_at = "2026-08-15T06:54:06.210Z"
last_activity = "2026-08-15T06:54:06.210Z"
revision = 1

[[messages]]
id = "01a00432-e8cf-76a8-b009-5178e232f6a5"
role = "user"
created_at = "2026-08-15T06:54:00.399Z"

[[messages.parts]]
type = "text"
text = "hello"

[workflow_execution_history]
entries = []
`;
    const file = new File([tempChatToml], "chat-export.toml", { type: "text/plain" });

    const result = await parseChatImportFile(file);

    expect(result.session.id).toBeNull();
    expect(result.session.user_id).toBeNull();
    expect(result.session.title).toBe("Temp Chat");
  });

  it("normalizes an omitted message id and materializes it for temp chat", async () => {
    const tempChatToml = `
[export_info]
format_version = "5.0"
exported_at = "2026-08-15T06:54:06.210Z"

[session]
title = "Temp Chat"
created_at = "2026-08-15T06:54:06.210Z"
last_activity = "2026-08-15T06:54:06.210Z"
revision = 1

[[messages]]
role = "user"
created_at = "2026-08-15T06:54:00.399Z"

[[messages.parts]]
type = "text"
text = "hello without an id"

[[messages]]
id = "01a00432-e8cf-76a8-b009-5178e232f6a5"
role = "assistant"
created_at = "2026-08-15T06:54:01.399Z"

[[messages.parts]]
type = "text"
text = "existing id"

[workflow_execution_history]
entries = []
`;
    const file = new File([tempChatToml], "chat-export.toml", { type: "text/plain" });

    const result = await parseChatImportFile(file);

    expect(result.messages[0].id).toBeNull();
    const materialized = materializeTempImportMessages(result.messages);
    expect(materialized[0].id).not.toBeNull();
    expect(materialized[1].id).toBe("01a00432-e8cf-76a8-b009-5178e232f6a5");
  });

  it.each([
    [
      "image",
      {
        type: "image",
        media_type: "image/png",
        media_asset_id: "33333333-3333-4333-8333-333333333333",
      },
    ],
    [
      "input audio",
      {
        type: "input_audio",
        media_type: "audio/wav",
        media_asset_id: "44444444-4444-4444-8444-444444444444",
        format: "wav",
      },
    ],
  ] as const)("preserves URL-less temp-chat %s parts", async (_kind, part) => {
    const tempChatData = {
      export_info: { format_version: "5.0", exported_at: "2026-08-15T06:54:06.210Z" },
      session: {
        title: "Temp Chat",
        created_at: "2026-08-15T06:54:06.210Z",
        last_activity: "2026-08-15T06:54:06.210Z",
        revision: 1,
      },
      messages: [
        {
          role: "user",
          parts: [part],
          created_at: "2026-08-15T06:54:00.399Z",
        },
      ],
      workflow_execution_history: { entries: [] },
    };
    const file = new File([JSON.stringify(tempChatData)], "chat-export.json", { type: "application/json" });

    const result = await parseChatImportFile(file);
    expect(result.messages[0].parts[0]).toMatchObject(part);

    const materialized = materializeTempImportMessages(result.messages);
    expect(materialized[0].parts[0]).toMatchObject(part);
  });
});
