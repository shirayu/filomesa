import { beforeAll, describe, expect, it } from "vitest";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { CHAT_ERROR_CODE } from "@/types/api/contracts.gen";
import { ChatImportError, parseChatImportFile } from "./chatImportParser";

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

const validChatHistoryJSON = {
  export_info: {
    format_version: "2.0",
    exported_at: "2024-01-01T00:00:00.000Z",
  },
  session: {
    id: "11111111-1111-4111-8111-111111111111",
    title: "Test Chat",
    user_id: "22222222-2222-4222-8222-222222222222",
    created_at: "2024-01-01T00:00:00.000Z",
    last_activity: "2024-01-01T00:00:00.000Z",
    revision: 1,
  },
  messages: [
    {
      id: "33333333-3333-4333-8333-333333333333",
      role: "user",
      parts: [{ type: "text", text: "Hello" }],
      text_content: "Hello",
      session_id: "11111111-1111-4111-8111-111111111111",
      user_id: "22222222-2222-4222-8222-222222222222",
      parent_chat_message_id: null,
      created_at: "2024-01-01T00:00:00.000Z",
    },
    {
      id: "44444444-4444-4444-8444-444444444444",
      role: "assistant",
      parts: [{ type: "text", text: "Hi there!" }],
      text_content: "Hi there!",
      session_id: "11111111-1111-4111-8111-111111111111",
      user_id: "22222222-2222-4222-8222-222222222222",
      parent_chat_message_id: "33333333-3333-4333-8333-333333333333",
      created_at: "2024-01-01T00:00:00.000Z",
    },
  ],
  workflow_execution_history: {
    entries: [],
    next_cursor: null,
  },
};

describe("parseChatImportFile", () => {
  it("should parse valid JSON file", async () => {
    const jsonContent = JSON.stringify(validChatHistoryJSON);
    const file = new File([jsonContent], "chat-export.json", { type: "application/json" });

    const result = await parseChatImportFile(file);

    // Normalization adds generation_request/generation_result/generation_telemetry/continuation_source_message_id/edited_source_message_id defaults
    expect(result.export_info).toEqual(validChatHistoryJSON.export_info);
    expect(result.session).toEqual(validChatHistoryJSON.session);
    expect(result.messages[0].parts).toEqual(validChatHistoryJSON.messages[0].parts);
    expect(extractDisplayText(result.messages[0])).toBe(validChatHistoryJSON.messages[0].text_content);
    expect(result.messages[0].role).toBe(validChatHistoryJSON.messages[0].role);
  });

  it("should parse valid TOML file", async () => {
    const tomlContent = `
[export_info]
format_version = "2.0"
exported_at = "2024-01-01T00:00:00.000Z"

[session]
id = "11111111-1111-4111-8111-111111111111"
title = "Test Chat"
user_id = "22222222-2222-4222-8222-222222222222"
created_at = "2024-01-01T00:00:00.000Z"
last_activity = "2024-01-01T00:00:00.000Z"
revision = 1

[[messages]]
id = "33333333-3333-4333-8333-333333333333"
role = "user"
content = "Hello"
session_id = "11111111-1111-4111-8111-111111111111"
user_id = "22222222-2222-4222-8222-222222222222"
created_at = "2024-01-01T00:00:00.000Z"

[[messages]]
id = "44444444-4444-4444-8444-444444444444"
role = "assistant"
content = "Hi there!"
session_id = "11111111-1111-4111-8111-111111111111"
user_id = "22222222-2222-4222-8222-222222222222"
parent_chat_message_id = "33333333-3333-4333-8333-333333333333"
created_at = "2024-01-01T00:00:00.000Z"

[workflow_execution_history]
entries = []
`;
    const file = new File([tomlContent], "chat-export.toml", { type: "text/plain" });

    const result = await parseChatImportFile(file);

    expect(result.export_info.format_version).toBe("2.0");
    expect(result.session.title).toBe("Test Chat");
    expect(result.messages).toHaveLength(2);
  });

  it("rejects a session revision outside the semantic contract", async () => {
    const file = new File(
      [JSON.stringify({ ...validChatHistoryJSON, session: { ...validChatHistoryJSON.session, revision: 0 } })],
      "chat-export.json",
      { type: "application/json" },
    );

    await expect(parseChatImportFile(file)).rejects.toMatchObject({
      code: CHAT_ERROR_CODE.IMPORT_INVALID_FORMAT,
    });
  });

  it("should reject unsupported file format", async () => {
    const file = new File(["test"], "chat-export.txt", { type: "text/plain" });

    await expect(parseChatImportFile(file)).rejects.toThrow(ChatImportError);
    await expect(parseChatImportFile(file)).rejects.toMatchObject({
      code: "error.chat.importInvalidFormat",
    });
  });

  it("should reject file larger than 10MB", async () => {
    const largeContent = "x".repeat(11 * 1024 * 1024); // 11MB
    const file = new File([largeContent], "large-chat.json", { type: "application/json" });

    await expect(parseChatImportFile(file)).rejects.toThrow(ChatImportError);
    await expect(parseChatImportFile(file)).rejects.toMatchObject({
      code: "error.chat.importFileTooLarge",
    });
  });

  it("should reject invalid JSON", async () => {
    const file = new File(["{ invalid json }"], "chat-export.json", { type: "application/json" });

    await expect(parseChatImportFile(file)).rejects.toThrow(ChatImportError);
    await expect(parseChatImportFile(file)).rejects.toMatchObject({
      code: "error.chat.importParseError",
    });
  });

  it("should reject missing export_info", async () => {
    const invalidData = {
      session: validChatHistoryJSON.session,
      messages: validChatHistoryJSON.messages,
    };
    const file = new File([JSON.stringify(invalidData)], "chat-export.json", { type: "application/json" });

    await expect(parseChatImportFile(file)).rejects.toThrow(ChatImportError);
    await expect(parseChatImportFile(file)).rejects.toMatchObject({
      code: "error.chat.importInvalidFormat",
    });
  });

  it("should reject unsupported format version", async () => {
    const invalidData = {
      ...validChatHistoryJSON,
      export_info: {
        format_version: "1.0",
        exported_at: "2024-01-01T00:00:00.000Z",
      },
    };
    const file = new File([JSON.stringify(invalidData)], "chat-export.json", { type: "application/json" });

    await expect(parseChatImportFile(file)).rejects.toThrow(ChatImportError);
    await expect(parseChatImportFile(file)).rejects.toMatchObject({
      code: "error.chat.importUnsupportedVersion",
    });
  });

  it.each(["2.0", "3.0", "4.0", "5.0"] as const)("accepts supported export format version %s", async (version) => {
    const data = {
      ...validChatHistoryJSON,
      export_info: {
        ...validChatHistoryJSON.export_info,
        format_version: version,
      },
    };
    const file = new File([JSON.stringify(data)], `chat-export-v${version}.json`, { type: "application/json" });

    const result = await parseChatImportFile(file);

    expect(result.export_info.format_version).toBe(version);
  });

  it("should reject missing session field", async () => {
    const invalidData = {
      export_info: validChatHistoryJSON.export_info,
      messages: validChatHistoryJSON.messages,
    };
    const file = new File([JSON.stringify(invalidData)], "chat-export.json", { type: "application/json" });

    await expect(parseChatImportFile(file)).rejects.toThrow(ChatImportError);
    await expect(parseChatImportFile(file)).rejects.toMatchObject({
      code: "error.chat.importInvalidFormat",
    });
  });

  it("should reject empty messages array", async () => {
    const invalidData = {
      ...validChatHistoryJSON,
      messages: [],
    };
    const file = new File([JSON.stringify(invalidData)], "chat-export.json", { type: "application/json" });

    await expect(parseChatImportFile(file)).rejects.toThrow(ChatImportError);
    await expect(parseChatImportFile(file)).rejects.toMatchObject({
      code: "error.chat.importInvalidFormat",
    });
  });

  it("should reject invalid message structure", async () => {
    const invalidData = {
      ...validChatHistoryJSON,
      messages: [
        {
          id: "msg-1",
          // missing role and content
        },
      ],
    };
    const file = new File([JSON.stringify(invalidData)], "chat-export.json", { type: "application/json" });

    await expect(parseChatImportFile(file)).rejects.toThrow(ChatImportError);
    await expect(parseChatImportFile(file)).rejects.toMatchObject({
      code: "error.chat.importInvalidFormat",
    });
  });

  it("should reject duplicate message ids", async () => {
    const invalidData = {
      ...validChatHistoryJSON,
      messages: [{ ...validChatHistoryJSON.messages[0] }, { ...validChatHistoryJSON.messages[1], id: "msg-1" }],
    };
    const file = new File([JSON.stringify(invalidData)], "chat-export.json", { type: "application/json" });

    await expect(parseChatImportFile(file)).rejects.toThrow(ChatImportError);
    await expect(parseChatImportFile(file)).rejects.toMatchObject({
      code: "error.chat.importInvalidFormat",
    });
  });

  it("v2 JSON: content-only messages are normalized to parts + text_content", async () => {
    const v2Data = {
      export_info: { format_version: "2.0", exported_at: "2024-01-01T00:00:00.000Z" },
      session: {
        id: "11111111-1111-4111-8111-111111111111",
        title: "V2 Chat",
        user_id: "22222222-2222-4222-8222-222222222222",
        created_at: "2024-01-01T00:00:00.000Z",
        last_activity: "2024-01-01T00:00:00.000Z",
        revision: 1,
      },
      messages: [
        {
          id: "33333333-3333-4333-8333-333333333333",
          role: "user",
          content: "Hello v2",
          session_id: "11111111-1111-4111-8111-111111111111",
          user_id: "22222222-2222-4222-8222-222222222222",
          parent_chat_message_id: null,
          created_at: "2024-01-01T00:00:00.000Z",
        },
        {
          id: "44444444-4444-4444-8444-444444444444",
          role: "assistant",
          content: "Reply v2",
          session_id: "11111111-1111-4111-8111-111111111111",
          user_id: "22222222-2222-4222-8222-222222222222",
          parent_chat_message_id: "33333333-3333-4333-8333-333333333333",
          created_at: "2024-01-01T00:00:00.000Z",
          metadata: { model: "gpt-4" },
        },
      ],
      workflow_execution_history: { entries: [], next_cursor: null },
    };
    const file = new File([JSON.stringify(v2Data)], "v2.json", { type: "application/json" });

    const result = await parseChatImportFile(file);

    expect(result.messages[0].parts).toEqual([{ type: "text", text: "Hello v2" }]);
    expect(extractDisplayText(result.messages[0])).toBe("Hello v2");
    expect(result.messages[1].parts).toEqual([{ type: "text", text: "Reply v2" }]);
    expect(extractDisplayText(result.messages[1])).toBe("Reply v2");
    // v2 metadata key is not mapped; generation_request defaults to null
    expect(result.messages[1].generation_request).toBeNull();
  });

  it("v2 TOML: content-only messages are normalized to parts + text_content", async () => {
    const tomlV2 = `
[export_info]
format_version = "2.0"
exported_at = "2024-01-01T00:00:00.000Z"

[session]
id = "11111111-1111-4111-8111-111111111111"
title = "V2 TOML"
user_id = "22222222-2222-4222-8222-222222222222"
created_at = "2024-01-01T00:00:00.000Z"
last_activity = "2024-01-01T00:00:00.000Z"
revision = 1

[[messages]]
id = "33333333-3333-4333-8333-333333333333"
role = "user"
content = "TOML message"
session_id = "11111111-1111-4111-8111-111111111111"
user_id = "22222222-2222-4222-8222-222222222222"
created_at = "2024-01-01T00:00:00.000Z"

[workflow_execution_history]
entries = []
`;
    const file = new File([tomlV2], "v2.toml", { type: "text/plain" });

    const result = await parseChatImportFile(file);

    expect(result.messages[0].parts).toEqual([{ type: "text", text: "TOML message" }]);
    expect(extractDisplayText(result.messages[0])).toBe("TOML message");
  });

  it("v3: existing parts and text_content are preserved as-is", async () => {
    const file = new File([JSON.stringify(validChatHistoryJSON)], "v3.json", { type: "application/json" });

    const result = await parseChatImportFile(file);

    expect(result.messages[0].parts).toEqual([{ type: "text", text: "Hello" }]);
    expect(extractDisplayText(result.messages[0])).toBe("Hello");
  });

  describe("detailed syntax and schema validations", () => {
    // biome-ignore lint/suspicious/noExplicitAny: helper for patch testing
    const runInvalidImportTest = async (patch: (data: any) => void, expectedMessage: string) => {
      const invalidData = JSON.parse(JSON.stringify(validChatHistoryJSON));
      patch(invalidData);
      const file = new File([JSON.stringify(invalidData)], "chat-export.json", { type: "application/json" });
      await expect(parseChatImportFile(file)).rejects.toThrow(expectedMessage);
    };

    it.each([
      [
        // biome-ignore lint/suspicious/noExplicitAny: helper
        (d: any) => {
          d.workflow_execution_history = "not-an-object";
        },
        "Invalid 'workflow_execution_history' field",
      ],
      [
        // biome-ignore lint/suspicious/noExplicitAny: helper
        (d: any) => {
          d.workflow_execution_history = { entries: "not-an-array" };
        },
        "Missing or invalid 'workflow_execution_history.entries' field",
      ],
      [
        // biome-ignore lint/suspicious/noExplicitAny: helper
        (d: any) => {
          d.workflow_execution_history = { entries: [], next_cursor: 123 };
        },
        "Invalid 'workflow_execution_history.next_cursor' field",
      ],
      [
        // biome-ignore lint/suspicious/noExplicitAny: helper
        (d: any) => {
          d.export_info = "not-an-object";
        },
        "Missing or invalid 'export_info' field",
      ],
      [
        // biome-ignore lint/suspicious/noExplicitAny: helper
        (d: any) => {
          d.export_info = { format_version: 123 };
        },
        "Missing or invalid 'export_info.format_version' field",
      ],
      [
        // biome-ignore lint/suspicious/noExplicitAny: helper
        (d: any) => {
          d.session = "not-an-object";
        },
        "Missing or invalid 'session' field",
      ],
      [
        // biome-ignore lint/suspicious/noExplicitAny: helper
        (d: any) => {
          d.session = { ...d.session, title: 123 };
        },
        "Missing or invalid 'session.title' field",
      ],
      [
        // biome-ignore lint/suspicious/noExplicitAny: helper
        (d: any) => {
          d.messages = "not-an-array";
        },
        "Missing or invalid 'messages' field: expected an array",
      ],
      [
        // biome-ignore lint/suspicious/noExplicitAny: helper
        (d: any) => {
          d.messages = ["not-an-object"];
        },
        "Invalid message at index 0: expected an object",
      ],
      [
        // biome-ignore lint/suspicious/noExplicitAny: helper
        (d: any) => {
          d.messages = [{ ...d.messages[0], id: 123 }];
        },
        "Invalid message at index 0: id must be a string",
      ],
      [
        // biome-ignore lint/suspicious/noExplicitAny: helper
        (d: any) => {
          d.messages = [{ ...d.messages[0], role: 123 }];
        },
        "Invalid message at index 0: missing or invalid 'role' field",
      ],
      [
        // biome-ignore lint/suspicious/noExplicitAny: helper
        (d: any) => {
          d.messages = [{ ...d.messages[0], content: undefined, parts: undefined }];
        },
        "Invalid message at index 0: missing or invalid 'content' field",
      ],
    ])("should reject invalid data format", async (patchFn, expectedMsg) => {
      await runInvalidImportTest(patchFn, expectedMsg);
    });
  });

  describe("nullable/missing timestamp and workflow history fields (regression for reported import failure)", () => {
    it("imports successfully when session.created_at/last_activity, messages[].created_at, and workflow_execution_history are all absent", async () => {
      const beforeImport = Date.now();
      const data = {
        export_info: validChatHistoryJSON.export_info,
        session: {
          id: validChatHistoryJSON.session.id,
          title: validChatHistoryJSON.session.title,
          user_id: validChatHistoryJSON.session.user_id,
          revision: validChatHistoryJSON.session.revision,
          // created_at/last_activity intentionally omitted
        },
        messages: [
          {
            id: validChatHistoryJSON.messages[0]?.id,
            role: validChatHistoryJSON.messages[0]?.role,
            parts: validChatHistoryJSON.messages[0]?.parts,
            session_id: validChatHistoryJSON.messages[0]?.session_id,
            user_id: validChatHistoryJSON.messages[0]?.user_id,
            parent_chat_message_id: null,
            // created_at intentionally omitted
          },
        ],
        // workflow_execution_history intentionally omitted
      };
      const file = new File([JSON.stringify(data)], "chat-export-missing-fields.json", { type: "application/json" });

      const result = await parseChatImportFile(file);
      const afterImport = Date.now();

      // Fallback policy: session timestamps default to the moment of import.
      expect(result.session.created_at).not.toBeNull();
      expect(result.session.last_activity).not.toBeNull();
      const createdAtMs = new Date(result.session.created_at ?? "").getTime();
      const lastActivityMs = new Date(result.session.last_activity ?? "").getTime();
      expect(createdAtMs).toBeGreaterThanOrEqual(beforeImport);
      expect(createdAtMs).toBeLessThanOrEqual(afterImport);
      expect(lastActivityMs).toBeGreaterThanOrEqual(beforeImport);
      expect(lastActivityMs).toBeLessThanOrEqual(afterImport);
      // Fallback policy: message created_at defaults to null (matches nullable Message.created_at).
      expect(result.messages[0]?.created_at).toBeNull();
      // Fallback policy: workflow_execution_history defaults to an empty history.
      expect(result.workflow_execution_history).toEqual({ entries: [], next_cursor: null });
    });
  });
});
