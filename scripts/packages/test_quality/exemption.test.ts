import fs from "node:fs";
import { describe, expect, it } from "vitest";
import { parse_typescript_exemption, typescript_comment_exemptions } from "./exemption";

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

// Fixtures write a template substitution opener as "@{" so the test source does not
// contain a literal placeholder inside a plain string.
const withSubstitutions = (source: string): string => source.replaceAll("@{", "$" + "{");

const exemptionRules = (source: string): readonly string[] =>
  typescript_comment_exemptions(withSubstitutions(source), { includeBlockComments: true }).flatMap((comment) =>
    comment.exemption === undefined ? [] : [comment.exemption.rule],
  );

describe("TypeScript comment exemptions after template literals and regex literals", () => {
  const cases: readonly (readonly [string, string])[] = [
    ["a substitution", "const a = `x @{b} y`;\n// lint: rule-a - reason\n"],
    ["a trailing comment after a substitution", "const a = `@{b}`; // lint: rule-a - reason\n"],
    ["a nested template", "const a = `x @{`y @{b}`} z`;\n// lint: rule-a - reason\n"],
    ["a substitution containing braces", "const a = `x @{{ k: 1 }.k} y`;\n// lint: rule-a - reason\n"],
    [
      "a substitution containing a function body",
      "const a = `@{(() => { return 1; })()}`;\n// lint: rule-a - reason\n",
    ],
    ["a tagged template", "const a = tag`x @{b} y`;\n// lint: rule-a - reason\n"],
    ["a template with several substitutions", "const a = `@{b} and @{c} and @{d}`;\n// lint: rule-a - reason\n"],
    ["a regex literal containing a backtick", "const a = /`/;\n// lint: rule-a - reason\n"],
    ["a regex literal containing a quote", "const a = /'/.test(b);\n// lint: rule-a - reason\n"],
    ["a JSX closing tag", "const a = <div>{`@{b}`}</div>;\n// lint: rule-a - reason\n"],
  ];

  it.each(cases)("recognizes the exemption after %s", (_name, source) => {
    expect(exemptionRules(source)).toEqual(["rule-a"]);
  });

  it("recognizes comments before and after a template", () => {
    const source =
      "// lint: rule-a - one\nconst a = `@{b}`;\n// lint: rule-b - two\nconst c = 1; // lint: rule-c - three\n";
    expect(exemptionRules(source)).toEqual(["rule-a", "rule-b", "rule-c"]);
  });

  it("does not report an exemption-like text inside a template or string", () => {
    const source = "const a = `// lint: rule-a - reason @{b}`;\nconst c = '// lint: rule-b - reason';\n";
    expect(exemptionRules(source)).toEqual([]);
  });

  it("keeps the exemption span on the comment text", () => {
    const source = "const a = `@{b}`; // lint: rule-a - reason\n";
    const resolved = withSubstitutions(source);
    const [comment] = typescript_comment_exemptions(resolved);
    expect(resolved.slice(comment?.start, comment?.end)).toBe("// lint: rule-a - reason");
  });
});
