import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-unhandled-clipboard-write";

describe("check-unhandled-clipboard-write", () => {
  let testDir: string;
  let testSrcDir: string;

  beforeEach(() => {
    testDir = fs.mkdtempSync(path.join(os.tmpdir(), "test-clipboard-"));
    testSrcDir = path.join(testDir, "frontend", "src");
    fs.mkdirSync(testSrcDir, { recursive: true });
  });

  afterEach(() => {
    fs.rmSync(testDir, { recursive: true, force: true });
  });

  const writeSrc = (name: string, content: string) => {
    const file = path.join(testSrcDir, name);
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, content);
  };

  it("flags copyToClipboard(...).then(...) with no .catch", () => {
    writeSrc(
      "foo.tsx",
      `
const handleClick = () => {
  copyToClipboard(url).then(() => toast.success("copied"));
};
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("try/catch");
  });

  it("flags bare await copyToClipboard(...) with no surrounding try/catch", () => {
    writeSrc(
      "bar.tsx",
      `
const handleClick = async () => {
  await copyToClipboard(url);
  toast.success("copied");
};
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
  });

  it("does not flag await copyToClipboard(...) wrapped in try/catch", () => {
    writeSrc(
      "ok.tsx",
      `
const handleClick = async () => {
  try {
    await copyToClipboard(url);
    handleSuccess("copied");
  } catch (error) {
    handleError(error, "Failed to copy link");
  }
};
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(0);
  });

  it("does not flag copyToClipboard(...).then(...).catch(...)", () => {
    writeSrc(
      "ok2.tsx",
      `
const handleClick = () => {
  copyToClipboard(url)
    .then(() => toast.success("copied"))
    .catch((error) => toast.error(error.message));
};
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(0);
  });

  it("does not flag await copyToClipboard(...) wrapped in try/catch inside a nested arrow function", () => {
    writeSrc(
      "nested.tsx",
      `
const CopyLinkButton = () => {
  const handleClick = async () => {
    try {
      await copyToClipboard(url);
      handleSuccess("copied");
    } catch (error) {
      handleError(error, "Failed to copy link");
    }
  };

  return <ActionButton onClick={() => handleClick()} />;
};
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(0);
  });

  it("suppresses violation with ignore comment on preceding line", () => {
    writeSrc(
      "suppressed.tsx",
      `
const handleClick = () => {
  // lint-ignore: unhandled-clipboard-write
  copyToClipboard(url).then(() => toast.success("copied"));
};
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(0);
  });

  it("does not scan test files", () => {
    writeSrc(
      "helper.test.tsx",
      `
const handleClick = () => {
  copyToClipboard(url).then(() => toast.success("copied"));
};
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(0);
  });

  it("detects multiple violations across files", () => {
    writeSrc(
      "a.tsx",
      `
const handleClick = () => {
  copyToClipboard(url).then(() => {});
};
`,
    );
    writeSrc(
      "b.tsx",
      `
const handleClick = async () => {
  await copyToClipboard(url);
};
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(2);
  });
});
