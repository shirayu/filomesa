import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { loadOpenApiBrandMaps, pascalCaseOperationId, schemaPropertyBrand } from "./openapi-brand-map";

describe("pascalCaseOperationId", () => {
  it("joins underscore-separated segments in PascalCase, matching @hey-api/openapi-ts naming", () => {
    expect(pascalCaseOperationId("get_chat_history_api_sessions__session_id__get")).toBe(
      "GetChatHistoryApiSessionsSessionIdGet",
    );
    expect(pascalCaseOperationId("deactivate_api_key_auth_api_keys__api_key_id__delete")).toBe(
      "DeactivateApiKeyAuthApiKeysApiKeyIdDelete",
    );
  });
});

describe("loadOpenApiBrandMaps", () => {
  const tempDirs: string[] = [];

  afterEach(() => {
    for (const dir of tempDirs) {
      fs.rmSync(dir, { recursive: true, force: true });
    }
    tempDirs.length = 0;
  });

  const writeOpenApi = (document: unknown): string => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "openapi-brand-map-"));
    const file = path.join(dir, "openapi.json");
    fs.writeFileSync(file, JSON.stringify(document));
    tempDirs.push(dir);
    return file;
  };

  it("maps schema properties tagged with x-brand, including nullable and array leaves", () => {
    const file = writeOpenApi({
      components: {
        schemas: {
          ChatSessionResponse: {
            properties: {
              id: { type: "string", format: "uuid", "x-brand": "SessionId" },
              user_id: { anyOf: [{ type: "string", "x-brand": "UserId" }, { type: "null" }] },
              title: { type: "string" },
            },
          },
          MediaDeleteRequest: {
            properties: {
              media_asset_ids: { type: "array", items: { type: "string", "x-brand": "MediaAssetId" } },
            },
          },
        },
      },
      paths: {},
    });

    const { schemaProperties } = loadOpenApiBrandMaps(file);

    expect(schemaProperties.get("ChatSessionResponse.id")).toBe("SessionId");
    expect(schemaProperties.get("ChatSessionResponse.user_id")).toBe("UserId");
    expect(schemaProperties.get("ChatSessionResponse.title")).toBeUndefined();
    expect(schemaProperties.get("MediaDeleteRequest.media_asset_ids")).toBe("MediaAssetId");
  });

  it("maps path parameters keyed by the PascalCase operationId, not the raw operationId", () => {
    const file = writeOpenApi({
      components: { schemas: {} },
      paths: {
        "/api/sessions/{session_id}/messages/{message_id}": {
          delete: {
            operationId: "delete_chat_message_api_sessions__session_id__messages__message_id__delete",
            parameters: [
              { name: "session_id", in: "path", schema: { type: "string", "x-brand": "SessionId" } },
              { name: "message_id", in: "path", schema: { type: "string", "x-brand": "MessageId" } },
              { name: "offset", in: "query", schema: { type: "integer" } },
            ],
          },
        },
      },
    });

    const { pathParameters } = loadOpenApiBrandMaps(file);

    expect(pathParameters.get("DeleteChatMessageApiSessionsSessionIdMessagesMessageIdDelete.session_id")).toBe(
      "SessionId",
    );
    expect(pathParameters.get("DeleteChatMessageApiSessionsSessionIdMessagesMessageIdDelete.message_id")).toBe(
      "MessageId",
    );
    expect(pathParameters.size).toBe(2);
  });
});

describe("schemaPropertyBrand", () => {
  it("matches schema names despite OpenAPI generator acronym casing", () => {
    const schemaProperties = new Map([["LLMProviderSettingsResponse.timeout_seconds", "DurationSeconds"]]);

    expect(schemaPropertyBrand({ schemaProperties }, "LlmProviderSettingsResponse", "timeout_seconds")).toBe(
      "DurationSeconds",
    );
  });

  it("matches FastAPI dash-separated Input/Output component names after generator normalization", () => {
    // FastAPI emits `Model-Input` / `Model-Output` component names when one model is used in
    // both request and response positions; @hey-api/openapi-ts strips the dash in the
    // generated TypeScript declaration names.
    const schemaProperties = new Map([
      ["GenerationTelemetry-Input.time_to_first_token_ms", "DurationMilliseconds"],
      ["GenerationTelemetry-Output.time_to_first_token_ms", "DurationMilliseconds"],
    ]);

    expect(schemaPropertyBrand({ schemaProperties }, "GenerationTelemetryInput", "time_to_first_token_ms")).toBe(
      "DurationMilliseconds",
    );
    expect(schemaPropertyBrand({ schemaProperties }, "GenerationTelemetryOutput", "time_to_first_token_ms")).toBe(
      "DurationMilliseconds",
    );
  });

  it("resolves writable variants of dash-separated component names through their base model", () => {
    const schemaProperties = new Map([["GenerationTelemetry-Input.time_to_first_token_ms", "DurationMilliseconds"]]);

    expect(
      schemaPropertyBrand({ schemaProperties }, "GenerationTelemetryInputWritable", "time_to_first_token_ms"),
    ).toBe("DurationMilliseconds");
  });
});
