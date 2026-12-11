import fs from "node:fs";
import { describe, expect, it } from "vitest";
import { parse_typescript_exemption } from "./exemption";

type FixtureRow = { language: "python" | "typescript"; source: string; rule?: string };
type Fixture = { accepted: FixtureRow[]; rejected: FixtureRow[] };

const parseFixture = (value: string): Fixture => {
  const parsed: unknown = JSON.parse(value);
  if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) {
    throw new Error("Expected a fixture object");
  }
  const parseRows = (rows: unknown): FixtureRow[] => {
    if (!Array.isArray(rows)) {
      throw new Error("Expected fixture rows");
    }
    return rows.map((row) => {
      if (
        typeof row !== "object" ||
        row === null ||
        !("language" in row) ||
        (row.language !== "python" && row.language !== "typescript") ||
        !("source" in row) ||
        typeof row.source !== "string" ||
        ("rule" in row && row.rule !== undefined && typeof row.rule !== "string")
      ) {
        throw new Error("Invalid fixture row");
      }
      return "rule" in row && typeof row.rule === "string"
        ? { language: row.language, source: row.source, rule: row.rule }
        : { language: row.language, source: row.source };
    });
  };
  if (!("accepted" in parsed) || !("rejected" in parsed)) {
    throw new Error("Expected accepted and rejected fixture rows");
  }
  return { accepted: parseRows(parsed.accepted), rejected: parseRows(parsed.rejected) };
};

const fixture = parseFixture(fs.readFileSync("config/lint/comment-exemption-fixtures.json", "utf8"));

describe("TypeScript comment exemption fixture", () => {
  it("accepts the shared valid rows", () => {
    for (const row of fixture.accepted.filter((candidate) => candidate.language === "typescript")) {
      expect(parse_typescript_exemption(row.source)?.rule).toBe(row.rule);
    }
  });

  it("rejects the shared false-marker rows", () => {
    for (const row of fixture.rejected.filter((candidate) => candidate.language === "typescript")) {
      expect(parse_typescript_exemption(row.source)).toBeUndefined();
    }
  });
});
