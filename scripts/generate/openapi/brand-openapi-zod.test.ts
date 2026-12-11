import { describe, expect, it } from "vitest";
import type { OpenApiBrandMaps } from "../../lib/openapi-brand-map";
import { brandZodSource } from "./brand-openapi-zod";

const brandMaps = (
  schemaProperties: Record<string, string>,
  pathParameters: Record<string, string> = {},
): OpenApiBrandMaps => ({
  schemaProperties: new Map(Object.entries(schemaProperties)),
  pathParameters: new Map(Object.entries(pathParameters)),
});

describe("brandZodSource", () => {
  it("inserts .transform() before .nullable()/.nullish(), preserving refinements chained before them", () => {
    const source = `import * as z from 'zod';

export const zChatMessageResponse = z.object({
    id: z.uuid().nullable(),
    session_id: z.uuid(),
    original_size_bytes: z.int().gte(0).nullish(),
    title: z.string()
});
`;
    const { text, brandedCount } = brandZodSource(
      source,
      brandMaps({
        "ChatMessageResponse.id": "MessageId",
        "ChatMessageResponse.session_id": "SessionId",
        "ChatMessageResponse.original_size_bytes": "ByteSize",
      }),
    );

    expect(brandedCount).toBe(3);
    expect(text).toContain("id: z.uuid().transform((v) => v as MessageId).nullable(),");
    expect(text).toContain("session_id: z.uuid().transform((v) => v as SessionId),");
    expect(text).toContain("original_size_bytes: z.int().gte(0).transform((v) => v as ByteSize).nullish(),");
    expect(text).toContain("title: z.string()");
  });

  it("casts default values after nullable wrappers to the branded output type", () => {
    const source = `import * as z from 'zod';

export const zUserSettingResponse = z.object({
    long_text_paste_auto_attach_threshold_bytes: z.int().gte(1).nullish().default(3072)
});
`;
    const { text, brandedCount } = brandZodSource(
      source,
      brandMaps({ "UserSettingResponse.long_text_paste_auto_attach_threshold_bytes": "ByteSize" }),
    );

    expect(brandedCount).toBe(1);
    expect(text).toContain(
      "long_text_paste_auto_attach_threshold_bytes: z.int().gte(1).transform((v) => v as ByteSize).nullish().default(3072 as ByteSize)",
    );
  });

  it("brands strict and loose object schemas emitted for closed or open additionalProperties", () => {
    const source = `import * as z from 'zod';

export const zUpdateExportLimitSettingsRequest = z.strictObject({
  export_job_retention_seconds: z.int().gt(0)
});

export const zExportLimitSettingsResponse = z.looseObject({
  export_job_max_archive_bytes: z.int().gt(0)
});
`;
    const { text, brandedCount } = brandZodSource(
      source,
      brandMaps({
        "UpdateExportLimitSettingsRequest.export_job_retention_seconds": "DurationSeconds",
        "ExportLimitSettingsResponse.export_job_max_archive_bytes": "ByteSize",
      }),
    );

    expect(brandedCount).toBe(2);
    expect(text).toContain("export_job_retention_seconds: z.int().gt(0).transform((v) => v as DurationSeconds)");
    expect(text).toContain("export_job_max_archive_bytes: z.int().gt(0).transform((v) => v as ByteSize)");
  });

  it("carries OpenAPI propertyNames constraints into generated record key validators", () => {
    const source = `import * as z from 'zod';

export const zChatTemplateKwargs = z.record(z.string(), zProviderOptionValue);
export const zChatTemplateKwargsWritable = z.record(z.string(), zProviderOptionValueWritable);
`;
    const { text } = brandZodSource(source, brandMaps({}), "generated.ts", {
      components: {
        schemas: {
          ChatTemplateKwargs: { propertyNames: { minLength: 1, pattern: "\\S" } },
        },
      },
    });

    expect(text).toContain('z.record(z.string().min(1).regex(new RegExp("\\\\S")), zProviderOptionValue)');
    expect(text).toContain('z.record(z.string().min(1).regex(new RegExp("\\\\S")), zProviderOptionValueWritable)');
  });

  it("brands array elements, not the whole array, preserving array-level refinements", () => {
    const source = `import * as z from 'zod';

export const zMediaDeleteRequest = z.object({
    media_asset_ids: z.array(z.uuid()).min(1).max(100)
});
`;
    const { text, brandedCount } = brandZodSource(
      source,
      brandMaps({ "MediaDeleteRequest.media_asset_ids": "MediaAssetId" }),
    );

    expect(brandedCount).toBe(1);
    expect(text).toContain("media_asset_ids: z.array(z.uuid().transform((v) => v as MediaAssetId)).min(1).max(100)");
  });

  it("brands path-parameter object properties keyed by the z<Operation>Path const name", () => {
    const source = `import * as z from 'zod';

export const zDeleteChatSessionApiSessionsSessionIdDeletePath = z.object({
    session_id: z.uuid()
});
`;
    const { text, brandedCount } = brandZodSource(
      source,
      brandMaps({}, { "DeleteChatSessionApiSessionsSessionIdDelete.session_id": "SessionId" }),
    );

    expect(brandedCount).toBe(1);
    expect(text).toContain("session_id: z.uuid().transform((v) => v as SessionId)");
  });

  it("brands query-parameter object properties keyed by the z<Operation>Query const name", () => {
    const source = `import * as z from 'zod';

export const zDeleteChatSessionApiSessionsSessionIdDeleteQuery = z.object({
    expected_revision: z.int().gte(1)
});
`;
    const { text, brandedCount } = brandZodSource(
      source,
      brandMaps({}, { "DeleteChatSessionApiSessionsSessionIdDelete.expected_revision": "SessionRevision" }),
    );

    expect(brandedCount).toBe(1);
    expect(text).toContain("expected_revision: z.int().gte(1).transform((v) => v as SessionRevision)");
  });

  it("inherits schema property brands for generated writable derived zod schemas", () => {
    const source = `import * as z from 'zod';

export const zCreateProviderRequest = z.object({
    id: z.string().min(1).max(64),
    name: z.string()
});

export const zCreateProviderRequestWritable = z.object({
    id: z.string().min(1).max(64),
    name: z.string()
});
`;
    const { text, brandedCount } = brandZodSource(source, brandMaps({ "CreateProviderRequest.id": "ProviderId" }));

    expect(brandedCount).toBe(2);
    expect(text).toContain("id: z.string().min(1).max(64).transform((v) => v as ProviderId),");
    expect(text).toContain("name: z.string()");
  });

  it("does not infer brands for writable helper zod schemas without a branded base schema", () => {
    const source = `import * as z from 'zod';

export const zJsonObjectInputWritable = z.object({
    id: z.string()
});

export const zJsonObjectOutputWritable = z.object({
    id: z.string()
});
`;
    const { text, brandedCount } = brandZodSource(source, brandMaps({ "OtherSchema.id": "ProviderId" }));

    expect(brandedCount).toBe(0);
    expect(text).toBe(source);
  });

  it("does not touch properties without an x-brand mapping", () => {
    const source = `import * as z from 'zod';

export const zPlain = z.object({
    title: z.string()
});
`;
    const { text, brandedCount } = brandZodSource(source, brandMaps({}));

    expect(brandedCount).toBe(0);
    expect(text).toBe(source);
  });

  it("does not touch non-object schema declarations", () => {
    const source = `import * as z from 'zod';

export const zChatSessionResponse = z.record(z.string(), z.uuid());
`;
    const { text, brandedCount } = brandZodSource(source, brandMaps({ "ChatSessionResponse.id": "SessionId" }));

    expect(brandedCount).toBe(0);
    expect(text).toBe(source);
  });

  it("brands non-exported z.object declarations because generated files may omit export on intermediate schemas", () => {
    const source = `import * as z from 'zod';

const zChatSessionResponse = z.object({
    id: z.uuid()
});
`;
    const { text, brandedCount } = brandZodSource(source, brandMaps({ "ChatSessionResponse.id": "SessionId" }));

    expect(brandedCount).toBe(1);
    expect(text).toContain("id: z.uuid().transform((v) => v as SessionId)");
  });

  it("brands nullable array elements before the element nullish wrapper", () => {
    const source = `import * as z from 'zod';

export const zMediaDeleteRequest = z.object({
    media_asset_ids: z.array(z.uuid().nullish()).min(1)
});
`;
    const { text, brandedCount } = brandZodSource(
      source,
      brandMaps({ "MediaDeleteRequest.media_asset_ids": "MediaAssetId" }),
    );

    expect(brandedCount).toBe(1);
    expect(text).toContain("media_asset_ids: z.array(z.uuid().transform((v) => v as MediaAssetId).nullish()).min(1)");
  });

  it("inserts a single sorted brand import right after the zod import", () => {
    const source = `// This file is auto-generated by @hey-api/openapi-ts

import * as z from 'zod';

export const zChatSessionResponse = z.object({
    id: z.uuid(),
    user_id: z.uuid()
});
`;
    const { text } = brandZodSource(
      source,
      brandMaps({ "ChatSessionResponse.id": "SessionId", "ChatSessionResponse.user_id": "UserId" }),
    );

    const lines = text.split("\n");
    expect(lines[0]).toBe("// This file is auto-generated by @hey-api/openapi-ts");
    expect(lines[2]).toBe("import * as z from 'zod';");
    expect(lines[3]).toBe('import type { SessionId, UserId } from "@/types/semantic-types.gen";');
  });

  it("inserts the brand import after the header comment when the zod import is absent", () => {
    const source = `// generated

export const zChatSessionResponse = z.object({
    id: z.uuid()
});
`;
    const { text } = brandZodSource(source, brandMaps({ "ChatSessionResponse.id": "SessionId" }));

    expect(text.split("\n").slice(0, 3)).toEqual([
      "// generated",
      'import type { SessionId } from "@/types/semantic-types.gen";',
      "",
    ]);
  });
});
