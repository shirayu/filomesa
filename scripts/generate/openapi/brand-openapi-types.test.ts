import { describe, expect, it } from "vitest";
import type { OpenApiBrandMaps } from "../../lib/openapi-brand-map";
import { brandTypesSource } from "./brand-openapi-types";

const brandMaps = (
  schemaProperties: Record<string, string>,
  pathParameters: Record<string, string> = {},
): OpenApiBrandMaps => ({
  schemaProperties: new Map(Object.entries(schemaProperties)),
  pathParameters: new Map(Object.entries(pathParameters)),
});

describe("brandTypesSource", () => {
  it("brands plain, nullable, optional-nullable, and array schema properties", () => {
    const source = `export type ChatSessionResponse = {
    /**
     * Id
     */
    id: string;
    /**
     * User Id
     */
    user_id: string | null;
    /**
     * Parent Id
     */
    parent_id?: string | null;
    title: string;
};

export type MediaDeleteRequest = {
    media_asset_ids: Array<string>;
};
`;
    const { text, brandedCount } = brandTypesSource(
      source,
      brandMaps({
        "ChatSessionResponse.id": "SessionId",
        "ChatSessionResponse.user_id": "UserId",
        "ChatSessionResponse.parent_id": "SessionId",
        "MediaDeleteRequest.media_asset_ids": "MediaAssetId",
      }),
    );

    expect(brandedCount).toBe(4);
    expect(text).toContain("id: SessionId;");
    expect(text).toContain("user_id: UserId | null;");
    expect(text).toContain("parent_id?: SessionId | null;");
    expect(text).toContain("title: string;");
    expect(text).toContain("media_asset_ids: Array<MediaAssetId>;");
  });

  it("brands nested operation parameter properties inside <Operation>Data types", () => {
    const source = `export type GetChatHistoryApiSessionsSessionIdGetData = {
    body?: never;
    path: {
        /**
         * Session Id
         */
        session_id: string;
    };
    query?: {
        expected_revision: number;
    };
    url: '/api/sessions/{session_id}';
};
`;
    const { text, brandedCount } = brandTypesSource(
      source,
      brandMaps(
        {},
        {
          "GetChatHistoryApiSessionsSessionIdGet.session_id": "SessionId",
          "GetChatHistoryApiSessionsSessionIdGet.expected_revision": "SessionRevision",
        },
      ),
    );

    expect(brandedCount).toBe(2);
    expect(text).toContain("session_id: SessionId;");
    expect(text).toContain("expected_revision: SessionRevision;");
  });

  it("brands nullable Depends-expanded workflow run query parameters", () => {
    const source = `export type ListWorkflowExecutionLogsApiWorkflowsExecutionsGetData = {
    query?: {
        run_id?: string | null;
    };
};
`;
    const { text, brandedCount } = brandTypesSource(
      source,
      brandMaps({}, { "ListWorkflowExecutionLogsApiWorkflowsExecutionsGet.run_id": "WorkflowRunId" }),
    );

    expect(brandedCount).toBe(1);
    expect(text).toContain("run_id?: WorkflowRunId | null;");
    expect(text).toContain('import type { WorkflowRunId } from "@/types/semantic-types.gen";');
  });

  it("inherits schema property brands for generated writable derived types", () => {
    const source = `export type CreateProviderRequest = {
    id: string;
    name: string;
};

export type CreateProviderRequestWritable = {
    id: string;
    name: string;
};
`;
    const { text, brandedCount } = brandTypesSource(source, brandMaps({ "CreateProviderRequest.id": "ProviderId" }));

    expect(brandedCount).toBe(2);
    expect(text).toContain("export type CreateProviderRequest = {\n    id: ProviderId;");
    expect(text).toContain("export type CreateProviderRequestWritable = {\n    id: ProviderId;");
    expect(text).toContain("name: string;");
  });

  it("does not infer brands for derived helper types without a branded base schema", () => {
    const source = `export type JsonObjectInputWritable = {
    id: string;
};

export type JsonObjectOutputWritable = {
    id: string;
};
`;
    const { text, brandedCount } = brandTypesSource(source, brandMaps({ "OtherSchema.id": "ProviderId" }));

    expect(brandedCount).toBe(0);
    expect(text).toBe(source);
  });

  it("does not touch properties without an x-brand mapping", () => {
    const source = `export type Plain = {
    title: string;
    count: number;
};
`;
    const { text, brandedCount } = brandTypesSource(source, brandMaps({}));

    expect(brandedCount).toBe(0);
    expect(text).toBe(source);
  });

  it("does not touch aliases and property shapes that are not generated type literals with identifier properties", () => {
    const source = `export type SessionIdValue = string;

export type ChatSessionResponse = {
    "session_id": string;
};

export type GetChatHistoryApiSessionsSessionIdGetData = {
    path: PathParams;
};
`;
    const { text, brandedCount } = brandTypesSource(
      source,
      brandMaps(
        {
          "ChatSessionResponse.session_id": "SessionId",
        },
        { "GetChatHistoryApiSessionsSessionIdGet.session_id": "SessionId" },
      ),
    );

    expect(brandedCount).toBe(0);
    expect(text).toBe(source);
  });

  it("inserts a single sorted brand import after the leading header comment", () => {
    const source = `// This file is auto-generated by @hey-api/openapi-ts

export type ChatSessionResponse = {
    id: string;
    user_id: string;
};
`;
    const { text } = brandTypesSource(
      source,
      brandMaps({ "ChatSessionResponse.id": "SessionId", "ChatSessionResponse.user_id": "UserId" }),
    );

    expect(text.split("\n")[0]).toBe("// This file is auto-generated by @hey-api/openapi-ts");
    expect(text).toContain('import type { SessionId, UserId } from "@/types/semantic-types.gen";');
    expect(text.indexOf("import type")).toBeLessThan(text.indexOf("export type ChatSessionResponse"));
  });
});
