import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { formatSummary, runCheck } from "./check-hardcode-audit";

describe("check-hardcode-audit", () => {
  let rootDir: string;

  const write = (relativePath: string, content: string) => {
    const file = path.join(rootDir, relativePath);
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, content);
  };

  beforeEach(() => {
    rootDir = fs.mkdtempSync(path.join(os.tmpdir(), "hardcode-audit-"));
  });

  afterEach(() => {
    fs.rmSync(rootDir, { recursive: true, force: true });
  });

  it("reports findings by category and scope", () => {
    write("frontend/src/app.ts", 'const url = "http://localhost:8000";\nconst key = "__temp__";\n');
    write("docs/example.md", "The dev server uses http://127.0.0.1:3000.\n");
    write("tests/example.test.ts", 'const fakePath = "/tmp/example";\n');

    const report = runCheck(rootDir);

    expect(report.total).toBe(4);
    expect(report.categories).toEqual(
      expect.arrayContaining([
        expect.objectContaining({ category: "localhost_port", count: 2 }),
        expect.objectContaining({ category: "sentinel_literal", count: 1 }),
        expect.objectContaining({ category: "tmp_path", count: 1 }),
      ]),
    );
    expect(report.findings).toEqual(
      expect.arrayContaining([
        expect.objectContaining({ category: "localhost_port", scope: "source", file: "frontend/src/app.ts" }),
        expect.objectContaining({ category: "localhost_port", scope: "docs", file: "docs/example.md" }),
        expect.objectContaining({ category: "tmp_path", scope: "test", file: "tests/example.test.ts" }),
      ]),
    );
  });

  it("excludes generated files and frontend locales", () => {
    write("frontend/src/types/api.gen.ts", 'const url = "http://localhost:8000";\n');
    write("frontend/src/locales/en/chat.json", '{"message": "http://localhost:8000"}\n');

    expect(runCheck(rootDir).findings).toHaveLength(0);
  });

  it("supports inline hardcode exemptions", () => {
    write("scripts/example.ts", 'const url = "http://localhost:8000"; // lint: hardcode-exempt - fixture\n');

    expect(runCheck(rootDir).findings).toHaveLength(0);
  });

  it("detects provider URLs, secret-like values, and numeric defaults", () => {
    write(
      "filomesa/example.py",
      [
        'PROVIDER_URL = "https://api.openai.com/v1"',
        'password = "local-password"',
        "DEFAULT_TIMEOUT_SECONDS = 30",
        "",
      ].join("\n"),
    );

    expect(runCheck(rootDir).categories.map((summary) => summary.category)).toEqual([
      "provider_url",
      "secret_like_value",
      "numeric_default",
    ]);
  });

  it("formats a compact summary for lint:all", () => {
    write("frontend/src/app.ts", 'const url = "http://localhost:8000";\n');

    expect(formatSummary(runCheck(rootDir, { maxFindingsPerCategory: 0 }))).toBe(
      "Hardcode audit summary: total=1 (localhost_port=1). Run task lint:hardcode:audit for sampled findings.",
    );
  });
});
