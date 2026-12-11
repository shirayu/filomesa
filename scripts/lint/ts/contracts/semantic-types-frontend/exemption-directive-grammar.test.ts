import ts from "@typescript/typescript6";
import { describe, expect, it } from "vitest";
import { CLOSED_CONTRACT_BOUNDARY_EXEMPTION } from "../closed-contract-widening/contracts.gen";
import { exemptionDirectives } from "./shared";

const TAG = CLOSED_CONTRACT_BOUNDARY_EXEMPTION;

const directivesIn = (source: string): readonly { reason: string }[] => {
  const sourceFile = ts.createSourceFile("sample.tsx", source, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
  return exemptionDirectives(sourceFile, TAG).map(({ reason }) => ({ reason }));
};

describe("exemption directive grammar: positive (line comment, closed vocabulary)", () => {
  it.each([
    ["zero whitespace after lint:", `// lint:${TAG} - legitimate reason text here`],
    ["one whitespace after lint:", `// lint: ${TAG} - legitimate reason text here`],
    ["two whitespace after lint:", `// lint:  ${TAG} - legitimate reason text here`],
    ["no space before dash", `// lint:${TAG}- legitimate reason text here`],
    ["indented directive", `    // lint:${TAG} - legitimate reason text here`],
  ])("%s", (_label, line) => {
    expect(directivesIn(`${line}\nconst value: string = "x";\n`)).toEqual([{ reason: "legitimate reason text here" }]);
  });

  it("matches inside a TSX file", () => {
    const source = [
      "const Component = () => {",
      `  // lint:${TAG} - legitimate reason text here`,
      "  const value: string = 'x';",
      "  return null;",
      "};",
      "void Component;",
    ].join("\n");
    expect(directivesIn(source)).toEqual([{ reason: "legitimate reason text here" }]);
  });

  const TEMPLATE_LITERAL_STATEMENT_LINES = [
    "declare const workflowId: string;",
    "declare const runId: string;",
    ["const templateResult = `", "$", "{workflowId}:", "$", "{runId}`;"].join(""),
    "void templateResult;",
  ];

  it("finds a directive that precedes a template literal elsewhere in the same file", () => {
    // Regression: a raw ts.Scanner.scan() pass desyncs on template literals without parser
    // context and silently drops comments that follow, dropping real exemption directives.
    const source = [
      `// lint:${TAG} - legitimate reason text here`,
      "const value: string = 'x';",
      "void value;",
      ...TEMPLATE_LITERAL_STATEMENT_LINES,
    ].join("\n");
    expect(directivesIn(source)).toEqual([{ reason: "legitimate reason text here" }]);
  });

  it("finds a directive that follows a template literal earlier in the same file", () => {
    const source = [
      ...TEMPLATE_LITERAL_STATEMENT_LINES,
      `// lint:${TAG} - legitimate reason text here`,
      "const value: string = 'x';",
      "void value;",
    ].join("\n");
    expect(directivesIn(source)).toEqual([{ reason: "legitimate reason text here" }]);
  });
});

describe("exemption directive grammar: negative (marker typo)", () => {
  it.each([
    ["notlint: prefix", `// notlint:${TAG} - legitimate reason text here`],
    ["xlint: prefix", `// xlint:${TAG} - legitimate reason text here`],
    ["x-lint: prefix", `// x-lint:${TAG} - legitimate reason text here`],
    ["lintx: suffix", `// lintx:${TAG} - legitimate reason text here`],
    ["hyphen-joined prefix", `// pre-lint:${TAG} - legitimate reason text here`],
    ["identifier-joined prefix", `// prelint:${TAG} - legitimate reason text here`],
  ])("%s is not a directive", (_label, line) => {
    expect(directivesIn(`${line}\nconst value: string = "x";\n`)).toEqual([]);
  });
});

describe("exemption directive grammar: negative (tag typo)", () => {
  const prefixTag = `x${TAG}`;
  const suffixTag = `${TAG}x`;
  const hyphenTag = `${TAG}-extra`;
  const underscoreTag = `${TAG}_extra`;

  it.each([
    ["prefix-extended tag", prefixTag],
    ["suffix-extended tag", suffixTag],
    ["hyphen-extended tag", hyphenTag],
    ["underscore-extended tag", underscoreTag],
  ])("%s is not a directive", (_label, tag) => {
    expect(directivesIn(`// lint:${tag} - legitimate reason text here\nconst value: string = "x";\n`)).toEqual([]);
  });

  it("prose embedding the tag as a substring is not a directive", () => {
    const source = `// see lint:${TAG}-policy docs for more detail\nconst value: string = "x";\n`;
    expect(directivesIn(source)).toEqual([]);
  });

  it("separator dash with no following whitespace is not a directive", () => {
    const source = `// lint:${TAG}-legitimate reason text here\nconst value: string = "x";\n`;
    expect(directivesIn(source)).toEqual([]);
  });
});

describe("exemption directive grammar: negative (block comment)", () => {
  it("single-line block comment is not a directive", () => {
    const source = `/* lint:${TAG} - legitimate reason text here */\nconst value: string = "x";\n`;
    expect(directivesIn(source)).toEqual([]);
  });

  it("multi-line block comment with marker on the first line is not a directive", () => {
    const source = [
      `/* lint:${TAG} - legitimate reason text here`,
      " * additional detail",
      " */",
      'const value: string = "x";',
    ].join("\n");
    expect(directivesIn(source)).toEqual([]);
  });

  it("multi-line block comment with marker on an interior line is not a directive", () => {
    const source = ["/*", ` * lint:${TAG} - legitimate reason text here`, " */", 'const value: string = "x";'].join(
      "\n",
    );
    expect(directivesIn(source)).toEqual([]);
  });

  it("multi-line block comment with marker on the last line is not a directive", () => {
    const source = ["/*", ` * lint:${TAG} - legitimate reason text here */`, 'const value: string = "x";'].join("\n");
    expect(directivesIn(source)).toEqual([]);
  });
});
