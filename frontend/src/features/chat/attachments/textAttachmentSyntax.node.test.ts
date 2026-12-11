import { describe, expect, it } from "vitest";
import {
  inferTextAttachmentSyntax,
  TEXT_ATTACHMENT_SYNTAX_ALIASES,
  TEXT_ATTACHMENT_SYNTAXES,
} from "./textAttachmentSyntax";
import { resolveTextAttachmentSyntaxExtension } from "./textAttachmentSyntaxExtensions";

describe("inferTextAttachmentSyntax", () => {
  it.each([
    ["notes.txt", "plainText"],
    ["deploy.log", "plainText"],
    [".env", "plainText"],
    ["config.ini", "plainText"],
    ["README.md", "markdown"],
    ["README.markdown", "markdown"],
    ["post.mdx", "markdown"],
    ["data.json", "json"],
    ["config.yaml", "yaml"],
    ["config.yml", "yaml"],
    ["script.js", "javascript"],
    ["component.jsx", "javascript"],
    ["script.ts", "typescript"],
    ["component.tsx", "typescript"],
    ["main.py", "python"],
    ["index.html", "html"],
    ["page.htm", "html"],
    ["style.css", "css"],
    ["query.sql", "sql"],
    ["run.sh", "shell"],
    ["run.bash", "shell"],
    ["run.zsh", "shell"],
    ["change.diff", "diff"],
    ["change.patch", "diff"],
  ] as const)("infers %s as %s", (filename, expected) => {
    expect(inferTextAttachmentSyntax(filename)).toBe(expected);
  });

  it("is case-insensitive for extensions", () => {
    expect(inferTextAttachmentSyntax("README.MD")).toBe("markdown");
    expect(inferTextAttachmentSyntax("DATA.JSON")).toBe("json");
  });

  it.each([
    ["Dockerfile", "shell"],
    ["dockerfile", "shell"],
    [".gitignore", "plainText"],
    [".npmrc", "plainText"],
    [".editorconfig", "plainText"],
  ] as const)("infers special filename %s as %s", (filename, expected) => {
    expect(inferTextAttachmentSyntax(filename)).toBe(expected);
  });

  it("does not let the naive extension split misread a dotfile as its own extension", () => {
    // A naive `split(".").pop()` on ".gitignore" would yield "gitignore" and
    // miss the plainText special-case; special filenames must be checked first.
    expect(inferTextAttachmentSyntax(".gitignore")).toBe("plainText");
  });

  it("falls back to plainText for unknown extensions", () => {
    expect(inferTextAttachmentSyntax("archive.tar.gz")).toBe("plainText");
    expect(inferTextAttachmentSyntax("data.parquet")).toBe("plainText");
  });

  it("falls back to plainText for filenames with no extension", () => {
    expect(inferTextAttachmentSyntax("LICENSE")).toBe("plainText");
    expect(inferTextAttachmentSyntax("Makefile")).toBe("plainText");
  });

  it("falls back to plainText for a filename that is only a dot", () => {
    expect(inferTextAttachmentSyntax(".")).toBe("plainText");
  });

  it("resolves the longest suffix when multiple dots are present", () => {
    expect(inferTextAttachmentSyntax("archive.tar.gz")).toBe("plainText");
    expect(inferTextAttachmentSyntax("component.test.ts")).toBe("typescript");
  });
});

describe("resolveTextAttachmentSyntaxExtension", () => {
  it("resolves an empty extension array for plainText", () => {
    expect(resolveTextAttachmentSyntaxExtension("plainText")).toEqual([]);
  });

  it.each(TEXT_ATTACHMENT_SYNTAXES.filter((syntax) => syntax !== "plainText"))(
    "resolves a non-empty extension array for %s",
    (syntax) => {
      const extensions = resolveTextAttachmentSyntaxExtension(syntax);
      expect(extensions.length).toBeGreaterThan(0);
    },
  );
});

describe("TEXT_ATTACHMENT_SYNTAX_ALIASES", () => {
  it("has an entry (possibly empty) for every syntax in TEXT_ATTACHMENT_SYNTAXES", () => {
    for (const syntax of TEXT_ATTACHMENT_SYNTAXES) {
      expect(TEXT_ATTACHMENT_SYNTAX_ALIASES[syntax]).toBeDefined();
    }
  });

  it.each([
    ["markdown", "md"],
    ["typescript", "ts"],
    ["shell", "sh"],
    ["python", "py"],
    ["javascript", "js"],
    ["yaml", "yml"],
    ["html", "htm"],
  ] as const)("includes '%s' -> alias '%s'", (syntax, alias) => {
    expect(TEXT_ATTACHMENT_SYNTAX_ALIASES[syntax]).toContain(alias);
  });
});
